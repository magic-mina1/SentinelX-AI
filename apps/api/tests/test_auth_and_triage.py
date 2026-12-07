"""Tests for JWT authentication (/auth/login, /auth/me) and auto triage workflow trigger."""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import hash_password
from app.models.users import User


@pytest.mark.asyncio
async def test_auth_login_and_me_flow(client: AsyncClient, db_session: AsyncSession) -> None:
    active_user = User(
        email="analyst@sentinelx.local",
        full_name="Abdullah Hammad",
        password_hash=hash_password("StrongPass123!"),
        role="analyst",
        is_active=True,
    )
    inactive_user = User(
        email="disabled@sentinelx.local",
        full_name="Disabled User",
        password_hash=hash_password("StrongPass123!"),
        role="viewer",
        is_active=False,
    )
    db_session.add_all([active_user, inactive_user])
    await db_session.commit()

    # 1. Invalid password -> 401
    bad_res = await client.post(
        "/api/v1/auth/login",
        json={"email": "analyst@sentinelx.local", "password": "wrong"},
    )
    assert bad_res.status_code == 401

    # 2. Inactive user -> 403
    inactive_res = await client.post(
        "/api/v1/auth/login",
        json={"email": "disabled@sentinelx.local", "password": "StrongPass123!"},
    )
    assert inactive_res.status_code == 403

    # 3. Valid login -> 200 with bearer token
    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": "analyst@sentinelx.local", "password": "StrongPass123!"},
    )
    assert login_res.status_code == 200
    body = login_res.json()
    assert body["token_type"] == "bearer"
    assert body["user"]["role"] == "analyst"
    token = body["access_token"]

    # 4. /auth/me returns user profile
    me_res = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert me_res.status_code == 200
    assert me_res.json()["email"] == "analyst@sentinelx.local"


@pytest.mark.asyncio
async def test_new_incident_auto_triggers_triage_workflow(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    user = User(
        email="lead@sentinelx.local",
        full_name="Team 1 Lead",
        password_hash=hash_password("Secret123!"),
        role="admin",
        is_active=True,
    )
    db_session.add(user)
    await db_session.commit()

    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": "lead@sentinelx.local", "password": "Secret123!"},
    )
    token = login_res.json()["access_token"]

    wazuh_headers = {"X-Wazuh-API-Key": get_settings().wazuh_ingest_api_key}
    ingest_res = await client.post(
        "/api/v1/integrations/wazuh/alerts",
        json={
            "external_event_id": "auto-triage-1",
            "timestamp": "2026-12-02T10:00:00Z",
            "rule": {
                "id": "5710",
                "level": 12,
                "description": "High severity SSH brute force",
                "groups": ["syslog", "sshd", "authentication_failed"],
            },
            "agent": {"id": "002", "name": "db-server-01", "ip": "192.0.2.20"},
            "data": {"srcip": "198.51.100.99", "srcuser": "root"},
        },
        headers=wazuh_headers,
    )
    assert ingest_res.status_code == 201
    incident_id = ingest_res.json()["incident_id"]

    runs_res = await client.get(
        "/api/v1/automation/runs",
        params={"incident_id": incident_id},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert runs_res.status_code == 200
    runs = runs_res.json()["items"]
    assert len(runs) == 1
    assert runs[0]["workflow_name"] == "workflow_a_triage"
    assert runs[0]["idempotency_key"] == f"incident-created-{incident_id}"


@pytest.mark.asyncio
async def test_ensure_demo_users_seeds_and_logs_in(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    from contextlib import asynccontextmanager
    from app.core import seed as seed_mod

    @asynccontextmanager
    async def _test_session_ctx():
        yield db_session

    monkeypatch.setattr(seed_mod, "AsyncSessionLocal", _test_session_ctx)
    await seed_mod.ensure_demo_users()
    # Calling twice is idempotent
    await seed_mod.ensure_demo_users()

    for email, expected_role in (
        ("admin@sentinelx.local", "admin"),
        ("analyst@sentinelx.local", "analyst"),
        ("viewer@sentinelx.local", "viewer"),
    ):
        res = await client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": "SentinelX123!"},
        )
        assert res.status_code == 200
        assert res.json()["user"]["role"] == expected_role
