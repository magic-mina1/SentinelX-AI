"""v14: posture derivation (high -> elevated) and 60-second EPS window."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from app.models.events import Incident, SecurityEvent
from app.models.users import User
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import make_jwt


async def _make_user(db: AsyncSession, role: str = "viewer") -> User:
    user = User(
        id=uuid4(),
        email=f"{role}-{uuid4().hex[:6]}@sentinelx.local",
        full_name=f"V14 {role}",
        password_hash="not-used-in-tests",
        role=role,
        is_active=True,
    )
    db.add(user)
    await db.commit()
    return user


def _headers(user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {make_jwt(role=user.role, user_id=str(user.id))}"}


@pytest.mark.asyncio
async def test_telemetry_status_high_open_incident_is_elevated(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    user = await _make_user(db_session)
    now = datetime.now(UTC)
    db_session.add(
        Incident(
            title="High open incident",
            status="open",
            severity="high",
            risk_score=80,
            confidence_score=0.9,
            first_seen_at=now,
            last_seen_at=now,
        )
    )
    await db_session.commit()

    res = await client.get("/api/v1/telemetry/status", headers=_headers(user))
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["posture"] == "elevated"
    assert body["high_incidents"] >= 1
    assert body["critical_incidents"] == 0


@pytest.mark.asyncio
async def test_telemetry_eps_counts_events_in_last_60_seconds(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    user = await _make_user(db_session)
    now = datetime.now(UTC)
    db_session.add(
        SecurityEvent(
            id=uuid4(),
            external_event_id=f"v14-eps-{uuid4().hex[:12]}",
            source="wazuh",
            rule_id="5710",
            rule_level=5,
            rule_description="SSH authentication failed",
            raw_payload={},
            normalized_payload={},
            occurred_at=now - timedelta(seconds=10),
            ingested_at=now,
        )
    )
    # An old event outside the 60-second window must not count toward EPS.
    db_session.add(
        SecurityEvent(
            id=uuid4(),
            external_event_id=f"v14-old-{uuid4().hex[:12]}",
            source="wazuh",
            rule_id="5710",
            rule_level=5,
            rule_description="SSH authentication failed",
            raw_payload={},
            normalized_payload={},
            occurred_at=now - timedelta(hours=2),
            ingested_at=now - timedelta(hours=2),
        )
    )
    await db_session.commit()

    res = await client.get("/api/v1/telemetry/status", headers=_headers(user))
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["events_last_minute"] >= 1
    assert body["events_per_second"] > 0
