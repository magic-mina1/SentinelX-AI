"""v10 Phase 4 tests: notifications, search, telemetry endpoints."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from app.core.config import get_settings
from app.models.events import Incident, SecurityEvent
from app.models.investigations import AttackTechnique, Investigation
from app.models.users import User
from app.services.notification_service import channels_for_severity
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import make_jwt


async def _make_user(db: AsyncSession, role: str = "analyst") -> User:
    user = User(
        id=uuid4(),
        email=f"{role}-{uuid4().hex[:6]}@sentinelx.local",
        full_name=f"Phase4 {role}",
        password_hash="not-used-in-tests",
        role=role,
        is_active=True,
    )
    db.add(user)
    await db.commit()
    return user


def _headers(user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {make_jwt(role=user.role, user_id=str(user.id))}"}


def test_channel_routing_by_severity() -> None:
    assert channels_for_severity("critical") == ["whatsapp", "sms", "email"]
    assert channels_for_severity("high") == ["whatsapp", "email"]
    assert channels_for_severity("medium") == ["email"]
    assert channels_for_severity("low") == ["email"]
    assert channels_for_severity("unknown") == ["email"]


@pytest.mark.asyncio
async def test_notification_preferences_test_alert_and_read_flow(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    user = await _make_user(db_session)
    headers = _headers(user)

    prefs = await client.get("/api/v1/notifications/preferences", headers=headers)
    assert prefs.status_code == 200, prefs.text
    assert prefs.json()["in_app_enabled"] is True

    updated = await client.patch(
        "/api/v1/notifications/preferences",
        json={"report_ready": False, "incident_alerts": True},
        headers=headers,
    )
    assert updated.status_code == 200
    assert updated.json()["report_ready"] is False

    alert = await client.post(
        "/api/v1/notifications/test-alert",
        json={"severity": "high", "title": "Test high", "message": "Hello"},
        headers=headers,
    )
    assert alert.status_code == 200, alert.text
    alert_body = alert.json()
    assert alert_body["status"] == "sent"
    assert alert_body["channels"] == ["whatsapp", "email"]
    notification_id = alert_body["notification"]["id"]
    assert alert_body["notification"]["is_read"] is False

    listed = await client.get("/api/v1/notifications", headers=headers)
    assert listed.status_code == 200
    assert listed.json()["unread_count"] == 1
    assert listed.json()["total"] == 1

    count = await client.get("/api/v1/notifications/unread-count", headers=headers)
    assert count.json()["unread_count"] == 1

    read = await client.patch(
        f"/api/v1/notifications/{notification_id}",
        json={"is_read": True},
        headers=headers,
    )
    assert read.status_code == 200
    assert read.json()["is_read"] is True
    assert read.json()["read_at"] is not None

    # Second notification, then read-all and unread filter.
    await client.post(
        "/api/v1/notifications/test-alert",
        json={"severity": "low", "title": "Second", "message": "Two"},
        headers=headers,
    )
    unread = await client.get("/api/v1/notifications?unread_only=true", headers=headers)
    assert unread.json()["total"] == 1
    read_all = await client.post("/api/v1/notifications/read-all", headers=headers)
    assert read_all.status_code == 200
    assert read_all.json()["updated"] == 1

    # Users cannot read another user's notification.
    other = await _make_user(db_session)
    fetched = await client.patch(
        f"/api/v1/notifications/{notification_id}",
        json={"is_read": False},
        headers=_headers(other),
    )
    assert fetched.status_code == 404


@pytest.mark.asyncio
async def test_incident_ingest_fans_out_notifications_respecting_preferences(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    opted_in = await _make_user(db_session)
    opted_out = await _make_user(db_session)
    prefs = await client.get(
        "/api/v1/notifications/preferences", headers=_headers(opted_out)
    )
    assert prefs.status_code == 200
    await client.patch(
        "/api/v1/notifications/preferences",
        json={"incident_alerts": False},
        headers=_headers(opted_out),
    )

    payload = {
        "external_event_id": f"phase4-{uuid4().hex}",
        "timestamp": datetime.now(UTC).isoformat(),
        "rule": {
            "id": "5710",
            "level": 12,
            "description": "SSH authentication failed",
            "groups": ["syslog", "sshd", "authentication_failed"],
        },
        "agent": {"id": "001", "name": "linux-server-01", "ip": "192.0.2.10"},
        "data": {"srcip": "192.0.2.25", "srcuser": "admin"},
    }
    res = await client.post(
        "/api/v1/integrations/wazuh/alerts",
        json=payload,
        headers={"X-Wazuh-API-Key": get_settings().wazuh_ingest_api_key},
    )
    assert res.status_code == 201, res.text
    incident_id = res.json()["incident_id"]
    assert incident_id

    list_in = await client.get("/api/v1/notifications", headers=_headers(opted_in))
    assert list_in.json()["total"] >= 1
    item = list_in.json()["items"][0]
    assert item["incident_id"] == incident_id
    assert item["type"] == "incident.created"
    assert "email" in item["channels"]

    list_out = await client.get("/api/v1/notifications", headers=_headers(opted_out))
    assert list_out.json()["total"] == 0


@pytest.mark.asyncio
async def test_global_search_finds_entities_and_is_rate_limited(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = await _make_user(db_session)
    now = datetime.now(UTC)
    incident = Incident(
        title="SSH brute force on prod-web",
        summary="Repeated SSH failures from scanner",
        status="open",
        severity="high",
        risk_score=70,
        confidence_score=0.8,
        first_seen_at=now - timedelta(minutes=5),
        last_seen_at=now,
    )
    db_session.add(incident)
    await db_session.flush()
    event = SecurityEvent(
        external_event_id=f"phase4-search-{uuid4().hex}",
        source="wazuh",
        rule_id="5710",
        rule_level=10,
        rule_description="SSH authentication failed for root",
        src_ip="203.0.113.9",
        username="root",
        event_category="authentication_failure",
        raw_payload={},
        normalized_payload={},
        occurred_at=now,
        ingested_at=now,
    )
    db_session.add(event)
    investigation = Investigation(
        id=uuid4(),
        incident_id=incident.id,
        status="completed",
        trigger_type="manual",
        executive_summary="SSH brute force investigation summary",
        limitations=[],
        evidence_sufficient=True,
    )
    db_session.add(investigation)
    await db_session.flush()
    db_session.add(
        AttackTechnique(
            investigation_id=investigation.id,
            tactic="Credential Access",
            technique_id="T1110",
            technique_name="Brute Force",
            confidence=0.9,
            evidence_ids=[],
            rationale="SSH failures",
        )
    )
    await db_session.commit()

    res = await client.get("/api/v1/search?q=SSH", headers=_headers(user))
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["query"] == "SSH"
    assert len(body["incidents"]) == 1
    assert len(body["events"]) == 1
    assert len(body["investigations"]) == 1
    assert body["results"]
    assert body["total"] >= 3

    by_ip = await client.get("/api/v1/search?q=203.0.113.9", headers=_headers(user))
    assert len(by_ip.json()["events"]) == 1
    by_tid = await client.get("/api/v1/search?q=T1110", headers=_headers(user))
    assert len(by_tid.json()["techniques"]) == 1

    monkeypatch.setattr(get_settings(), "search_rate_limit_requests", 1)
    # Already used 3 requests? The limiter counts all search hits; create a new user key.
    limited_user = await _make_user(db_session)
    first = await client.get("/api/v1/search?q=SSH", headers=_headers(limited_user))
    second = await client.get("/api/v1/search?q=SSH", headers=_headers(limited_user))
    third = await client.get("/api/v1/search?q=SSH", headers=_headers(limited_user))
    assert first.status_code == 200
    assert second.status_code == 429
    assert third.status_code == 429
    assert third.json()["error"]["code"] == "RATE_LIMITED"


@pytest.mark.asyncio
async def test_telemetry_status_is_derived_from_data(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    user = await _make_user(db_session, role="viewer")
    now = datetime.now(UTC)
    db_session.add(
        Incident(
            title="High severity incident",
            status="open",
            severity="high",
            risk_score=75,
            confidence_score=0.8,
            first_seen_at=now,
            last_seen_at=now,
        )
    )
    db_session.add(
        SecurityEvent(
            external_event_id=f"phase4-telemetry-{uuid4().hex}",
            source="wazuh",
            rule_id="5710",
            rule_level=10,
            rule_description="Event for telemetry",
            occurred_at=now,
            ingested_at=now,
            raw_payload={},
            normalized_payload={},
        )
    )
    await db_session.commit()

    res = await client.get("/api/v1/telemetry/status", headers=_headers(user))
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["status"] == "elevated"
    assert body["posture"] == "elevated"
    assert body["open_incidents"] >= 1
    assert body["high_incidents"] >= 1
    assert body["events_last_minute"] >= 1
    assert body["events_per_second"] > 0
    assert body["last_event_at"] is not None
    assert body["db"] == "connected"
    assert body["last_updated"]
