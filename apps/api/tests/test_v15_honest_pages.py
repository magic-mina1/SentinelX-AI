"""Tests for v15 honest pages: timeline, response actions, automation status, agents status."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from app.core.config import get_settings
from app.models.events import Incident, IncidentEvent, SecurityEvent
from app.models.investigations import AgentRun, Investigation, ResponseAction
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import make_jwt


def _h(role: str = "analyst") -> dict[str, str]:
    return {"Authorization": f"Bearer {make_jwt(role)}"}


async def _seed_incident(db_session: AsyncSession, *, event_count: int = 3) -> Incident:
    now = datetime.now(UTC)
    incident = Incident(
        title="Seeded incident for v15 tests",
        summary="seed",
        status="open",
        severity="high",
        risk_score=80,
        first_seen_at=now,
        last_seen_at=now,
    )
    db_session.add(incident)
    await db_session.flush()
    for i in range(event_count):
        ev = SecurityEvent(
            external_event_id=f"v15-ev-{uuid4()}",
            source="wazuh",
            rule_id="5710",
            rule_level=10,
            rule_description="SSH authentication failed",
            src_ip="203.0.113.50",
            occurred_at=now - timedelta(seconds=i),
            raw_payload={},
            normalized_payload={},
        )
        db_session.add(ev)
        await db_session.flush()
        db_session.add(
            IncidentEvent(incident_id=incident.id, event_id=ev.id, correlation_rule="test")
        )
    await db_session.commit()
    return incident


@pytest.mark.asyncio
async def test_timeline_returns_real_events(client: AsyncClient, db_session: AsyncSession) -> None:
    incident = await _seed_incident(db_session, event_count=13)
    res = await client.get(f"/api/v1/incidents/{incident.id}/timeline", headers=_h())
    assert res.status_code == 200, res.text
    body = res.json()
    events = [i for i in body["items"] if i["entry_type"] == "event"]
    assert len(events) == 13
    assert all("185.199.110.72" not in i["title"] for i in body["items"])


@pytest.mark.asyncio
async def test_response_actions_list_and_approve(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    incident = await _seed_incident(db_session, event_count=1)
    inv = Investigation(incident_id=incident.id, status="completed")
    db_session.add(inv)
    await db_session.flush()
    action = ResponseAction(
        incident_id=incident.id,
        investigation_id=inv.id,
        action_type="isolate_host",
        priority="high",
        description="Isolate the affected host",
        operational_risk="medium",
        approval_status="pending",
    )
    db_session.add(action)
    await db_session.commit()

    listed = await client.get("/api/v1/response-actions?status=pending", headers=_h("viewer"))
    assert listed.status_code == 200, listed.text
    items = listed.json()["items"]
    assert any(str(i["id"]) == str(action.id) for i in items)

    # Approval resumes the graph only when a factory is set; baseline has none.
    monkeypatch.setattr(get_settings(), "investigation_agent_registry", "")
    approved = await client.patch(
        f"/api/v1/response-actions/{action.id}/approve",
        json={"comment": "ok"},
        headers=_h("analyst"),
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["approval_status"] == "approved"


@pytest.mark.asyncio
async def test_automation_status_not_configured(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "n8n_webhook_base_url", "")
    res = await client.get("/api/v1/automation/status", headers=_h("viewer"))
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["configured"] is False
    assert "N8N_WEBHOOK_BASE_URL" in body["reason"]


@pytest.mark.asyncio
async def test_automation_runs_real_rows(client: AsyncClient, db_session: AsyncSession) -> None:
    incident = await _seed_incident(db_session, event_count=1)
    res = await client.get(
        f"/api/v1/automation/runs?incident_id={incident.id}", headers=_h("viewer")
    )
    assert res.status_code == 200, res.text
    assert res.json()["total"] == 0


@pytest.mark.asyncio
async def test_agents_status_five_rows_real_db(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    incident = await _seed_incident(db_session, event_count=1)
    inv = Investigation(incident_id=incident.id, status="completed")
    db_session.add(inv)
    await db_session.flush()
    now = datetime.now(UTC)
    db_session.add(
        AgentRun(
            investigation_id=inv.id,
            agent_name="log_analyst",
            step_order=1,
            status="completed",
            duration_ms=42,
            started_at=now,
        )
    )
    await db_session.commit()

    res = await client.get("/api/v1/agents/status", headers=_h("viewer"))
    assert res.status_code == 200, res.text
    rows = res.json()
    # ai/agents/__init__.py registers 5 agents (not 6); we return the real 5.
    assert len(rows) == 5
    by_name = {r["agent_name"]: r for r in rows}
    assert by_name["log_analyst"]["last_status"] == "completed"
    assert by_name["log_analyst"]["duration_ms"] == 42
    assert by_name["log_analyst"]["run_count"] == 1
    assert by_name["threat_hunter"]["last_status"] is None
    assert by_name["threat_hunter"]["run_count"] == 0
