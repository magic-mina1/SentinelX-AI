"""v10 Phase 1 security tests: trusted proxy IPs, docs gating, headers."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from app.core.config import Settings
from app.core.security import resolve_client_ip
from app.models.events import Incident
from app.models.investigations import AuditLog
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.requests import Request

from tests.conftest import make_jwt


def _request(client_host: str, xff: str | None = None) -> Request:
    headers = [(b"x-forwarded-for", xff.encode())] if xff is not None else []
    return Request({"type": "http", "headers": headers, "client": (client_host, 1234)})


def _cfg(**overrides) -> Settings:
    base = {
        "_env_file": None,
        "trusted_proxy_enabled": False,
        "trusted_proxy_ips": "10.0.0.1,10.0.0.2",
    }
    base.update(overrides)
    return Settings(**base)


def test_resolve_client_ip_ignores_spoofed_header_by_default():
    cfg = _cfg()
    assert resolve_client_ip(_request("127.0.0.1", "203.0.113.50"), cfg) == "127.0.0.1"


def test_resolve_client_ip_uses_leftmost_untrusted_ip_for_trusted_proxy():
    cfg = _cfg(trusted_proxy_enabled=True)
    req = _request("10.0.0.1", "203.0.113.50, 10.0.0.2")
    assert resolve_client_ip(req, cfg) == "203.0.113.50"


def test_resolve_client_ip_ignores_header_from_untrusted_peer():
    cfg = _cfg(trusted_proxy_enabled=True)
    assert resolve_client_ip(_request("198.51.100.10", "203.0.113.50"), cfg) == "198.51.100.10"


def test_resolve_client_ip_malformed_header_falls_back_to_peer():
    cfg = _cfg(trusted_proxy_enabled=True)
    assert resolve_client_ip(_request("10.0.0.1", "not-an-ip, ???"), cfg) == "10.0.0.1"



@pytest.mark.asyncio
async def test_audit_log_records_resolved_ip_and_ignores_spoofed_header(
    client: AsyncClient, db_session: AsyncSession
):
    now = datetime.now(UTC)
    incident = Incident(
        id=uuid4(),
        title="v10 audit ip test",
        status="open",
        severity="high",
        risk_score=70,
        first_seen_at=now,
        last_seen_at=now,
    )
    db_session.add(incident)
    await db_session.commit()
    response = await client.post(
        f"/api/v1/incidents/{incident.id}/investigate",
        headers={
            "Authorization": f"Bearer {make_jwt(role='admin')}",
            "X-Forwarded-For": "203.0.113.99",
        },
    )
    assert response.status_code == 202
    log = (
        await db_session.execute(
            select(AuditLog).where(AuditLog.action == "investigation.started")
        )
    ).scalar_one()
    assert log.ip_address == "127.0.0.1"



@pytest.mark.asyncio
async def test_security_headers_and_no_store(client: AsyncClient):
    health = await client.get("/api/v1/health")
    assert health.headers["X-Content-Type-Options"] == "nosniff"
    assert health.headers["X-Frame-Options"] == "DENY"
    assert health.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert "default-src 'none'" in health.headers["Content-Security-Policy"]
    assert health.headers["Permissions-Policy"] == "geolocation=(), microphone=(), camera=()"

    login = await client.post(
        "/api/v1/auth/login", json={"email": "nobody@example.test", "password": "wrong-password"}
    )
    assert login.headers["Cache-Control"] == "no-store"
    report = await client.post(
        "/api/v1/reports/generate",
        json={
            "start_date": (datetime.now(UTC) - timedelta(days=1)).isoformat(),
            "end_date": datetime.now(UTC).isoformat(),
            "scope": "full",
            "format": "pdf",
            "language": "en",
        },
    )
    assert report.headers["Cache-Control"] == "no-store"

    assert (await client.get("/docs")).status_code == 200
    assert (await client.get("/redoc")).status_code == 200



@pytest.mark.asyncio
async def test_docs_and_openapi_disabled_in_production(monkeypatch):
    import app.main as main_module

    prod = Settings(
        _env_file=None,
        app_env="production",
        enable_docs_in_prod=False,
        jwt_secret_key="p" * 40,
        wazuh_ingest_api_key="w" * 40,
        database_url="postgresql+asyncpg://user:pass@db.example.test/sentinelx",
    )
    monkeypatch.setattr(main_module, "get_settings", lambda: prod)
    app = main_module.create_app()
    from httpx import ASGITransport

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        for path in ("/docs", "/redoc", "/api/v1/openapi.json"):
            assert (await ac.get(path)).status_code == 404
