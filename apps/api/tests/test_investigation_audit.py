"""Audit trail for investigation start and failure."""

from datetime import UTC, datetime, timedelta

import pytest
from app.core.config import get_settings
from app.models.investigations import AuditLog
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import make_jwt
from tests.test_wazuh_ingestion import _ssh_failed_alert

ANALYST_ID = "00000000-0000-0000-0000-0000000000a1"


async def _incident_with_failures(client: AsyncClient) -> str:
    settings = get_settings()
    wazuh = {"X-Wazuh-API-Key": settings.wazuh_ingest_api_key}
    base = datetime.now(UTC) - timedelta(minutes=5)
    incident_id = None
    for i in range(4):
        ts = (base + timedelta(seconds=30 * i)).isoformat()
        res = await client.post(
            "/api/v1/integrations/wazuh/alerts",
            json=_ssh_failed_alert(f"audit-ssh-{i}", ts, "203.0.113.88"),
            headers=wazuh,
        )
        assert res.status_code == 201, res.text
        incident_id = res.json()["incident_id"]
    return incident_id


@pytest.mark.asyncio
async def test_investigation_start_is_audited_with_actor(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    incident_id = await _incident_with_failures(client)
    headers = {"Authorization": f"Bearer {make_jwt('analyst', ANALYST_ID)}"}
    res = await client.post(f"/api/v1/incidents/{incident_id}/investigate", headers=headers)
    assert res.status_code == 202, res.text

    logs = (
        (await db_session.execute(select(AuditLog).where(AuditLog.action == "investigation.started")))
        .scalars()
        .all()
    )
    assert len(logs) == 1
    assert str(logs[0].actor_id) == ANALYST_ID
    assert str(logs[0].resource_id) == res.json()["investigation_id"]
    assert logs[0].details["incident_id"] == incident_id


# ---------------------------------------------------------------- failure audit
SECRET_MARKER = "SECRET-TOKEN-must-not-be-logged"


def build_failing_registry():
    from ai.agents import build_registry

    def broken_log_analyst(agent_input):
        raise RuntimeError(SECRET_MARKER)

    registry = build_registry()
    registry.register("log_analyst", broken_log_analyst)
    return registry


async def _failed_logs(db_session: AsyncSession) -> list[AuditLog]:
    return (
        (await db_session.execute(select(AuditLog).where(AuditLog.action == "investigation.failed")))
        .scalars()
        .all()
    )


@pytest.mark.asyncio
async def test_agent_failure_is_audited_without_raw_error_text(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    settings = get_settings()
    monkeypatch.setattr(
        settings, "investigation_agent_registry", "tests.test_investigation_audit:build_failing_registry"
    )
    monkeypatch.setattr(settings, "investigation_checkpoint_path", str(tmp_path / "checkpoints.db"))
    incident_id = await _incident_with_failures(client)
    headers = {"Authorization": f"Bearer {make_jwt('analyst', ANALYST_ID)}"}
    res = await client.post(f"/api/v1/incidents/{incident_id}/investigate", headers=headers)
    assert res.status_code == 202, res.text
    await client.get(res.json()["stream_url"], headers=headers)

    logs = await _failed_logs(db_session)
    assert len(logs) == 1
    assert logs[0].actor_id is None
    assert logs[0].details["reason"] == "agent_failure"
    assert logs[0].details["incident_id"] == incident_id
    assert SECRET_MARKER not in str(logs[0].details)


@pytest.mark.asyncio
async def test_graph_crash_is_audited_after_rollback(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    import app.integrations.investigation_graph as graph_module

    async def exploding_stream(*args, **kwargs):
        raise RuntimeError(SECRET_MARKER)
        yield  # pragma: no cover - makes this an async generator

    settings = get_settings()
    monkeypatch.setattr(
        settings, "investigation_agent_registry", "tests.test_investigation_audit:build_failing_registry"
    )
    monkeypatch.setattr(settings, "investigation_checkpoint_path", str(tmp_path / "checkpoints.db"))
    monkeypatch.setattr(graph_module, "stream_graph", exploding_stream)
    incident_id = await _incident_with_failures(client)
    headers = {"Authorization": f"Bearer {make_jwt('analyst', ANALYST_ID)}"}
    res = await client.post(f"/api/v1/incidents/{incident_id}/investigate", headers=headers)
    await client.get(res.json()["stream_url"], headers=headers)

    logs = await _failed_logs(db_session)
    assert len(logs) == 1
    assert logs[0].details["reason"] == "graph_execution_error"
    assert SECRET_MARKER not in str(logs[0].details)
