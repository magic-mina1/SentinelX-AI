"""v10 Phase 2 security tests: rate limits, logout/sessions/jti, bootstrap, SSE resume."""

from contextlib import asynccontextmanager
from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

import jwt
import pytest
from app.core.config import get_settings
from app.core.security import (
    argon2_available,
    create_access_token,
    hash_password,
    verify_password,
)
from app.models.events import Incident
from app.models.users import User, UserSession
from app.services.investigation_service import InvestigationService
from httpx import AsyncClient
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import make_jwt


async def _add_user(db_session: AsyncSession, email: str = "ops@sentinelx.local") -> User:
    user = User(
        email=email,
        full_name="Ops User",
        password_hash=hash_password("StrongPass123!"),
        role="analyst",
        is_active=True,
    )
    db_session.add(user)
    await db_session.commit()
    return user


@pytest.mark.asyncio
async def test_login_rate_limit_after_failed_attempts(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await _add_user(db_session)
    for _ in range(5):
        res = await client.post(
            "/api/v1/auth/login",
            json={"email": "ops@sentinelx.local", "password": "wrong-password"},
        )
        assert res.status_code == 401
    blocked = await client.post(
        "/api/v1/auth/login",
        json={"email": "ops@sentinelx.local", "password": "StrongPass123!"},
    )
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "RATE_LIMITED"


@pytest.mark.asyncio
async def test_logout_revokes_session_jti(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await _add_user(db_session)
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": "ops@sentinelx.local", "password": "StrongPass123!"},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]
    payload = jwt.decode(token, get_settings().jwt_secret_key, algorithms=["HS256"])
    assert payload.get("jti")
    session_row = (
        await db_session.execute(select(UserSession).where(UserSession.jti == payload["jti"]))
    ).scalar_one()
    assert session_row.revoked_at is None

    headers = {"Authorization": f"Bearer {token}"}
    assert (await client.get("/api/v1/auth/me", headers=headers)).status_code == 200
    logout = await client.post("/api/v1/auth/logout", headers=headers)
    assert logout.status_code == 200
    assert logout.json()["status"] == "logged_out"
    assert (await client.get("/api/v1/auth/me", headers=headers)).status_code == 401
    assert (await client.post("/api/v1/auth/logout", headers=headers)).status_code == 401


def test_access_token_includes_jti_and_argon2_optional() -> None:
    token, _ = create_access_token(user_id="u1", email="a@b.test", role="viewer")
    payload = jwt.decode(token, get_settings().jwt_secret_key, algorithms=["HS256"])
    assert payload["jti"]

    hashed = hash_password("AnotherPass123!", scheme="argon2")
    if argon2_available():
        assert hashed.startswith("$argon2")
    else:
        assert hashed.startswith("scrypt$")
    assert verify_password("AnotherPass123!", hashed)
    assert not verify_password("wrong", hashed)
    if not argon2_available():
        assert verify_password("x", "$argon2id$v=19$m=1,t=1,p=1$bad$bad") is False


@pytest.mark.asyncio
async def test_production_bootstrap_admin_created_without_demo_users(
    db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.core import seed as seed_mod

    @asynccontextmanager
    async def _test_session_ctx():
        yield db_session

    fake_settings = SimpleNamespace(
        app_env="production",
        seed_demo_users=False,
        bootstrap_admin_email="Root@SentinelX.local",
        bootstrap_admin_password=SecretStr("BootstrapPass123!"),
        bootstrap_admin_name="Root Admin",
    )
    monkeypatch.setattr(seed_mod, "AsyncSessionLocal", _test_session_ctx)
    monkeypatch.setattr(seed_mod, "get_settings", lambda: fake_settings)
    await seed_mod.ensure_demo_users()
    await seed_mod.ensure_demo_users()

    users = (await db_session.execute(select(User))).scalars().all()
    assert len(users) == 1
    assert users[0].email == "root@sentinelx.local"
    assert users[0].role == "admin"
    assert users[0].password_hash != "BootstrapPass123!"
    assert verify_password("BootstrapPass123!", users[0].password_hash)


@pytest.mark.asyncio
async def test_sse_event_ids_and_last_event_id_resume(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "investigation_agent_registry", "")
    now = datetime.now(UTC)
    incident = Incident(
        id=uuid4(),
        title="SSE resume test",
        status="open",
        severity="high",
        risk_score=70,
        first_seen_at=now,
        last_seen_at=now,
    )
    db_session.add(incident)
    await db_session.commit()
    headers = {"Authorization": f"Bearer {make_jwt(role='analyst')}"}
    trigger = await client.post(
        f"/api/v1/incidents/{incident.id}/investigate", headers=headers
    )
    assert trigger.status_code == 202
    stream_url = trigger.json()["stream_url"]

    first = await client.get(stream_url, headers=headers)
    assert first.status_code == 200
    assert "id: 1\nretry: 3000\nevent: investigation_started" in first.text
    assert "id: 2\nretry: 3000\nevent: investigation_completed" in first.text

    resumed = await client.get(
        stream_url, headers={**headers, "Last-Event-ID": "1"}
    )
    assert "event: investigation_started" not in resumed.text
    assert "id: 2\n" in resumed.text
    assert "event: investigation_completed" in resumed.text

    replay_all = await client.get(stream_url, headers=headers)
    assert "id: 1\n" in replay_all.text and "id: 2\n" in replay_all.text


@pytest.mark.asyncio
async def test_sse_client_disconnect_marks_investigation_partial(
    db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "investigation_agent_registry", "")
    now = datetime.now(UTC)
    incident = Incident(
        id=uuid4(),
        title="SSE disconnect test",
        status="open",
        severity="high",
        risk_score=70,
        first_seen_at=now,
        last_seen_at=now,
    )
    db_session.add(incident)
    await db_session.commit()
    service = InvestigationService(db_session)
    trigger = await service.trigger_investigation(incident.id)
    stream = service.stream_investigation(trigger.investigation_id)
    first_event = await anext(stream)
    assert "investigation_started" in first_event
    await stream.aclose()
    inv = await service.inv_repo.get_investigation(trigger.investigation_id)
    assert inv is not None
    assert inv.status == "partial"
    assert inv.completed_at is not None
