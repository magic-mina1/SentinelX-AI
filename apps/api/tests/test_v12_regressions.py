"""v12 regressions: notifications auth/alias and telemetry posture derivation."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from app.models.events import Incident
from app.models.users import User
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import make_jwt


async def _make_user(db: AsyncSession, role: str = "analyst") -> User:
    user = User(
        id=uuid4(),
        email=f"{role}-{uuid4().hex[:6]}@sentinelx.local",
        full_name=f"V12 {role}",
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
async def test_notifications_list_requires_token(client: AsyncClient) -> None:
    res = await client.get("/api/v1/notifications")
    assert res.status_code == 401, res.text


@pytest.mark.asyncio
async def test_post_read_alias_marks_notification_read(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    user = await _make_user(db_session)
    headers = _headers(user)
    alert = await client.post(
        "/api/v1/notifications/test-alert",
        json={"severity": "low", "title": "Alias check", "message": "Read me"},
        headers=headers,
    )
    assert alert.status_code == 200, alert.text
    notification_id = alert.json()["notification"]["id"]

    read = await client.post(
        f"/api/v1/notifications/{notification_id}/read", headers=headers
    )
    assert read.status_code == 200, read.text
    assert read.json()["is_read"] is True
    assert read.json()["read_at"] is not None


@pytest.mark.asyncio
async def test_telemetry_status_empty_database(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    user = await _make_user(db_session, role="viewer")
    res = await client.get("/api/v1/telemetry/status", headers=_headers(user))
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["posture"] == "secure"
    assert body["event_rate"] == 0.0
    assert body["events_per_second"] == 0.0
    assert body["events_last_minute"] == 0


@pytest.mark.asyncio
async def test_telemetry_status_critical_open_incident(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    user = await _make_user(db_session, role="viewer")
    now = datetime.now(UTC)
    db_session.add(
        Incident(
            title="Critical open incident",
            status="open",
            severity="critical",
            risk_score=95,
            confidence_score=0.9,
            first_seen_at=now,
            last_seen_at=now,
        )
    )
    await db_session.commit()

    res = await client.get("/api/v1/telemetry/status", headers=_headers(user))
    assert res.status_code == 200, res.text
    assert res.json()["posture"] == "critical"
    assert res.json()["critical_incidents"] >= 1
