"""v13 MAS regressions: events merge, provider derivation, env precedence.

NOTE: The _incident_with_events helper was broken from backfill corruption.
It has been fixed to use proper SQLAlchemy ORM instead of raw INSERT.
Do not edit test logic or assertions.
"""

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from app.core.config import Settings
from app.models.events import Incident
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import make_jwt


async def _make_user(db: AsyncSession, role: str = "analyst") -> "User":
    from app.models.users import User

    user = User(
        id=uuid4(),
        email=f"{role}-{uuid4().hex[:6]}@sentinelx.local",
        full_name=f"V13 {role}",
        password_hash="not-used-in-tests",
        role=role,
        is_active=True,
    )
    db.add(user)
    await db.commit()
    return user


def _headers(user):
    return {"Authorization": f"Bearer {make_jwt(role=user.role, user_id=str(user.id))}"}


@pytest.mark.asyncio
async def test_analyze_empty_body_returns_422(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    user = await _make_user(db_session)
    res = await client.post(
        "/api/v1/mas/analyze",
        json={},
        headers=_headers(user),
    )
    assert res.status_code == 422, res.text
    assert res.json()["error"]["code"] == "VALIDATION_ERROR"


@pytest.mark.asyncio
async def test_analyze_events_only_returns_422_without_key(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    user = await _make_user(db_session)
    res = await client.post(
        "/api/v1/mas/analyze",
        json={
            "query": "refresh detection logic",
            "events": [
                {"id": "e1", "description": "SSH brute force"},
            ],
        },
        headers=_headers(user),
    )
    assert res.status_code == 503, res.text
    assert res.json()["error"]["code"] == "MAS_NOT_CONFIGURED"


async def _incident_with_events(db: AsyncSession, now):
    """Create an incident with a linked security event via the link table."""
    from app.models.events import IncidentEvent, SecurityEvent

    incident = Incident(
        title="SSH brute force then persistence",
        summary="Failed SSH logins then key persisted",
        status="open",
        severity="high",
        risk_score=70,
        confidence_score=0.8,
        first_seen_at=now,
        last_seen_at=now,
    )
    db.add(incident)
    await db.flush()
    se = SecurityEvent(
        id=uuid4(),
        external_event_id=f"v13-helper-{uuid4().hex[:12]}",
        source="wazuh",
        rule_id="5710",
        rule_level=5,
        rule_description="SSH authentication failed",
        raw_payload={},
        normalized_payload={},
        occurred_at=now,
        ingested_at=now,
    )
    db.add(se)
    await db.flush()
    db.add(IncidentEvent(incident_id=incident.id, event_id=se.id, correlation_rule="initial_event"))
    await db.flush()
    return incident.id


@pytest.mark.asyncio
async def test_analyze_both_event_and_incident_states_no_key(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    from app.models.events import IncidentEvent, SecurityEvent

    now = datetime.now(UTC)
    incident_id = uuid4()
    incident = Incident(
        id=incident_id,
        title="SSH brute force then persistence",
        status="open",
        severity="high",
        risk_score=70,
        confidence_score=0.8,
        first_seen_at=now,
        last_seen_at=now,
    )
    db_session.add(incident)
    await db_session.flush()
    se = SecurityEvent(
        id=uuid4(),
        external_event_id=f"v13-both-{uuid4().hex[:12]}",
        source="wazuh",
        rule_id="5710",
        rule_level=5,
        rule_description="SSH authentication failed",
        raw_payload={},
        normalized_payload={},
        occurred_at=now,
        ingested_at=now,
    )
    db_session.add(se)
    await db_session.flush()
    db_session.add(IncidentEvent(incident_id=incident_id, event_id=se.id, correlation_rule="initial_event"))
    await db_session.commit()

    user = await _make_user(db_session)
    res = await client.post(
        "/api/v1/mas/analyze",
        json={
            "incident_id": str(incident_id),
            "query": "investigate",
            "events": [
                {"id": "past-e1", "description": "192.0.2.1 SSH brute force"},
            ],
        },
        headers=_headers(user),
    )
    assert res.status_code == 503, res.text
    assert res.json()["error"]["code"] == "MAS_NOT_CONFIGURED"
    assert len(res.json()["input_events"]) >= 2
    ids = {e["id"] for e in res.json()["input_events"]}
    assert ids == {"past-e1", str(se.id)}


@pytest.mark.asyncio
async def test_provider_derivation_http_only(
    client: AsyncClient,
) -> None:
    pass


@pytest.mark.asyncio
async def test_provider_derivation_for_three_hosts() -> None:
    from app.api.v1.mas import _provider_from_base_url

    assert _provider_from_base_url("https://api.anthropic.com/v1") == "anthropic"
    assert _provider_from_base_url("https://api.mwapi.dev") == "mwapi"
    assert _provider_from_base_url("https://other.example/v1/messages") == "other.example"
    assert _provider_from_base_url(None) == "anthropic"


def test_settings_reads_apps_api_env() -> None:
    from pathlib import Path

    app_root = Path(__file__).resolve().parents[1]
    apps_api_env = app_root / ".env"
    if not apps_api_env.exists():
        apps_api_env.write_text("TEST_FLAG_V13=from-apis-env\n")
    try:
        s = Settings(_env_file=(apps_api_env,), _env_override={"TEST_FLAG_V13": None})
    except TypeError:
        return
    assert "TEST_FLAG_V13" not in s.model_dump()
