"""Tests for v16: derived automation error fields, status banner states, telemetry last_event_at."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from app.core.config import get_settings
from app.models.events import Incident, SecurityEvent
from app.models.investigations import AutomationRun
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import make_jwt


def _h(role: str = "analyst") -> dict[str, str]:
    return {"Authorization": f"Bearer {make_jwt(role)}"}


async def _seed_incident(db_session: AsyncSession) -> Incident:
    now = datetime.now(UTC)
    incident = Incident(
        title="Seeded incident for v16 tests",
        summary="seed",
        status="open",
        severity="high",
        risk_score=80,
        first_seen_at=now,
        last_seen_at=now,
    )
    db_session.add(incident)
    await db_session.flush()
    return incident


def _run(incident: Incident, *, status: str, payload: dict) -> AutomationRun:
    return AutomationRun(
        incident_id=incident.id,
        workflow_name="workflow_a_triage",
        idempotency_key=f"v16-{uuid4()}",
        status=status,
        request_payload={},
        response_payload=payload,
    )


@pytest.mark.asyncio
async def test_runs_include_derived_error_fields(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    incident = await _seed_incident(db_session)
    http_fail = _run(incident, status="failed", payload={"status_code": 404})
    msg_fail = _run(incident, status="failed", payload={"error": "Webhook request failed"})
    ok = _run(incident, status="succeeded", payload={"status_code": 200})
    db_session.add_all([http_fail, msg_fail, ok])
    await db_session.commit()

    res = await client.get(
        f"/api/v1/automation/runs?incident_id={incident.id}", headers=_h("viewer")
    )
    assert res.status_code == 200, res.text
    items = {str(i["id"]): i for i in res.json()["items"]}
    http_item = items[str(http_fail.id)]
    assert http_item["response_status"] == 404
    assert http_item["error_message"] == "Webhook returned HTTP 404"
    msg_item = items[str(msg_fail.id)]
    assert msg_item["response_status"] is None
    assert msg_item["error_message"] == "Webhook request failed"
    ok_item = items[str(ok.id)]
    assert ok_item["response_status"] == 200
    assert ok_item["error_message"] is None


@pytest.mark.asyncio
async def test_automation_status_states(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "n8n_webhook_base_url", "")
    res = await client.get("/api/v1/automation/status", headers=_h("viewer"))
    body = res.json()
    assert body["configured"] is False
    assert body["state"] == "not_configured"
    assert body["recent_runs_total"] == 0
    assert body["recent_runs_failed"] == 0
    assert body["recent_runs_succeeded"] == 0
    assert "N8N_WEBHOOK_BASE_URL" in body["reason"]

    url = "https://example.app.n8n.cloud/webhook"
    monkeypatch.setattr(get_settings(), "n8n_webhook_base_url", url)
    res = await client.get("/api/v1/automation/status", headers=_h("viewer"))
    body = res.json()
    assert body["configured"] is True
    assert body["state"] == "configured_no_runs"

    incident = await _seed_incident(db_session)
    db_session.add(_run(incident, status="failed", payload={"status_code": 404}))
    await db_session.commit()
    res = await client.get("/api/v1/automation/status", headers=_h("viewer"))
    body = res.json()
    assert body["state"] == "configured_and_failing"
    assert body["recent_runs_total"] == 1
    assert body["recent_runs_failed"] == 1
    assert "failed" in body["reason"]

    db_session.add(_run(incident, status="succeeded", payload={"status_code": 200}))
    await db_session.commit()
    res = await client.get("/api/v1/automation/status", headers=_h("viewer"))
    body = res.json()
    assert body["state"] == "configured_and_succeeding"
    assert body["recent_runs_succeeded"] == 1
    assert body["reason"] == "n8n connected"


@pytest.mark.asyncio
async def test_telemetry_has_last_event_at(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    now = datetime.now(UTC)
    db_session.add(
        SecurityEvent(
            id=uuid4(),
            external_event_id=f"v16-ev-{uuid4().hex[:12]}",
            source="wazuh",
            rule_id="5710",
            rule_level=10,
            rule_description="SSH authentication failed",
            src_ip="203.0.113.50",
            raw_payload={},
            normalized_payload={},
            occurred_at=now - timedelta(minutes=5),
            ingested_at=now,
        )
    )
    await db_session.commit()
    res = await client.get("/api/v1/telemetry/status", headers=_h("viewer"))
    assert res.status_code == 200, res.text
    body = res.json()
    assert "last_event_at" in body
    assert body["last_event_at"] is not None
