"""End-to-end tests for investigations, SSE streaming, approvals, automation, close, and dashboard."""

import hashlib
import hmac
import json
from datetime import UTC, datetime
from functools import partial

import httpx
import pytest
from app.core.config import get_settings
from httpx import AsyncClient

from tests.conftest import make_jwt


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("langgraph", "decision"),
    [(False, "approved"), (True, "approved"), (True, "rejected")],
    ids=["baseline", "langgraph-approve", "langgraph-reject"],
)
async def test_full_investigation_approval_and_close_flow(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
    langgraph: bool,
    decision: str,
) -> None:
    factory = "ai.mocks:build_mock_registry" if langgraph else ""
    settings = get_settings()
    monkeypatch.setattr(settings, "investigation_agent_registry", factory)
    monkeypatch.setattr(settings, "investigation_checkpoint_path", str(tmp_path / "checkpoints.db"))
    deliveries = []

    if langgraph:

        def receive_webhook(request: httpx.Request) -> httpx.Response:
            assert request.headers["X-SentinelX-Webhook-Key"] == settings.n8n_webhook_secret
            signature = hmac.new(
                settings.n8n_webhook_secret.encode(), request.content, hashlib.sha256
            ).hexdigest()
            assert request.headers["X-N8N-Signature"] == signature
            deliveries.append(json.loads(request.content))
            return httpx.Response(200, json={"execution_id": str(len(deliveries))})

        monkeypatch.setattr(settings, "n8n_webhook_base_url", "https://n8n.test/webhook")
        monkeypatch.setattr(
            httpx, "AsyncClient", partial(AsyncClient, transport=httpx.MockTransport(receive_webhook))
        )

    wazuh_headers = {"X-Wazuh-API-Key": get_settings().wazuh_ingest_api_key}
    analyst_headers = {"Authorization": f"Bearer {make_jwt('analyst')}"}
    viewer_headers = {"Authorization": f"Bearer {make_jwt('viewer')}"}

    # 1. Ingest a Wazuh alert to create an incident
    ingest_res = await client.post(
        "/api/v1/integrations/wazuh/alerts",
        json={
            "external_event_id": "e2e-ssh-1",
            "timestamp": datetime.now(UTC).isoformat(),
            "rule": {
                "id": "5710",
                "level": 10,
                "description": "SSH authentication failed",
                "groups": ["syslog", "sshd", "authentication_failed"],
            },
            "agent": {"id": "001", "name": "linux-server-01", "ip": "192.0.2.10"},
            "data": {"srcip": "203.0.113.50", "srcuser": "admin"},
        },
        headers=wazuh_headers,
    )
    assert ingest_res.status_code == 201
    incident_id = ingest_res.json()["incident_id"]

    if langgraph:
        from tests.test_wazuh_ingestion import _ssh_failed_alert

        extra = await client.post(
            "/api/v1/integrations/wazuh/alerts",
            json=_ssh_failed_alert("e2e-ssh-2", datetime.now(UTC).isoformat(), "203.0.113.50"),
            headers=wazuh_headers,
        )
        assert extra.status_code == 201
        assert extra.json()["incident_id"] == incident_id

    # 2. Viewer cannot trigger investigation
    res_forbidden = await client.post(f"/api/v1/incidents/{incident_id}/investigate", headers=viewer_headers)
    assert res_forbidden.status_code == 403

    # 3. Analyst triggers investigation -> 202 Accepted
    inv_res = await client.post(f"/api/v1/incidents/{incident_id}/investigate", headers=analyst_headers)
    assert inv_res.status_code == 202
    investigation_id = inv_res.json()["investigation_id"]
    stream_url = inv_res.json()["stream_url"]

    queued = await client.get(stream_url, headers=viewer_headers)
    assert '"status": "queued"' in queued.text
    assert "event: agent_started" not in queued.text

    # 4. Stream SSE checkpoints
    sse_res = await client.get(stream_url, headers=analyst_headers)
    assert sse_res.status_code == 200
    assert "event: investigation_started" in sse_res.text
    if langgraph:
        assert sse_res.text.count("event: agent_started") == 5, sse_res.text
        assert sse_res.text.count("event: agent_completed") == 5, sse_res.text
        assert "event: investigation_waiting_approval" in sse_res.text
    else:
        assert "event: agent_completed" not in sse_res.text
        assert "event: investigation_completed" in sse_res.text

    # 5. Fetch investigation detail
    detail_res = await client.get(f"/api/v1/investigations/{investigation_id}", headers=viewer_headers)
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert detail["status"] == ("partial" if langgraph else "completed")
    assert detail["evidence_sufficient"] is langgraph
    assert len(detail["agent_runs"]) == (5 if langgraph else 0)
    assert len(detail["evidence"]) == (2 if langgraph else 1)
    if langgraph:
        assert all(run["status"] == "completed" for run in detail["agent_runs"])
        assert detail["attack_techniques"][0]["evidence_ids"][0] in {
            item["id"] for item in detail["evidence"]
        }
    else:
        assert detail["limitations"]
        assert detail["attack_techniques"] == []
    assert len(detail["response_actions"]) == 1
    action_id = detail["response_actions"][0]["id"]

    # 6. Check incident evidence & timeline
    ev_res = await client.get(f"/api/v1/incidents/{incident_id}/evidence", headers=viewer_headers)
    assert ev_res.status_code == 200
    assert len(ev_res.json()["items"]) == (2 if langgraph else 1)

    tl_res = await client.get(f"/api/v1/incidents/{incident_id}/timeline", headers=viewer_headers)
    assert tl_res.status_code == 200
    assert any(item["entry_type"] == "event" for item in tl_res.json()["items"])

    reopened = await client.get(f"/api/v1/incidents/{incident_id}", headers=viewer_headers)
    assert reopened.status_code == 200
    assert reopened.json()["latest_investigation_id"] == detail["id"]

    approval_trigger = {
        "incident_id": incident_id,
        "workflow_name": "workflow_b_approval",
        "response_action_id": action_id,
        "idempotency_key": "manual-approval",
    }
    pending = await client.post("/api/v1/automation/trigger", json=approval_trigger, headers=analyst_headers)
    assert pending.status_code == 409
    assert all(item["event"] != "response_action.approved" for item in deliveries)

    if langgraph:
        import sqlite3

        with sqlite3.connect(settings.investigation_checkpoint_path) as checkpoint:
            assert (
                checkpoint.execute(
                    "SELECT count(*) FROM checkpoints WHERE thread_id = ?",
                    (f"inv-{investigation_id}",),
                ).fetchone()[0]
                > 0
            )

    # 7. Save the decision and resume the persisted graph.
    app_res = await client.post(
        f"/api/v1/incidents/{incident_id}/approvals",
        json={"action_id": action_id, "decision": decision, "comment": "Reviewed authentication evidence"},
        headers=analyst_headers,
    )
    assert app_res.status_code == 200
    assert app_res.json()["approval_status"] == decision
    after = await client.get(f"/api/v1/investigations/{investigation_id}", headers=viewer_headers)
    assert after.json()["status"] == "completed"
    if langgraph:
        assert after.json()["completed_at"] is not None
        assert len(after.json()["agent_runs"]) == 5

    replay = await client.post("/api/v1/automation/trigger", json=approval_trigger, headers=analyst_headers)
    assert replay.status_code == (202 if decision == "approved" else 409)
    rejected = await client.post(
        f"/api/v1/incidents/{incident_id}/approvals",
        json={"action_id": action_id, "decision": "rejected", "comment": "Changed decision"},
        headers=analyst_headers,
    )
    assert rejected.status_code == 409

    # 8. Idempotent automation trigger
    auto_payload = {
        "incident_id": incident_id,
        "workflow_name": "workflow_a_triage",
        "idempotency_key": f"triage-{incident_id}",
    }
    auto1 = await client.post("/api/v1/automation/trigger", json=auto_payload, headers=analyst_headers)
    auto2 = await client.post("/api/v1/automation/trigger", json=auto_payload, headers=analyst_headers)
    assert auto1.status_code == 202
    assert auto1.json()["automation_run_id"] == auto2.json()["automation_run_id"]

    runs_res = await client.get(
        "/api/v1/automation/runs", params={"incident_id": incident_id}, headers=viewer_headers
    )
    assert runs_res.status_code == 200
    assert runs_res.json()["total"] == (3 if decision == "approved" else 2)

    # 9. Close incident
    close_res = await client.post(
        f"/api/v1/incidents/{incident_id}/close",
        json={"resolution_note": "Confirmed unauthorized attempts blocked."},
        headers=analyst_headers,
    )
    assert close_res.status_code == 200
    assert close_res.json()["status"] == "closed"
    assert close_res.json()["closed_at"].endswith("Z")

    # 10. Dashboard summary
    dash_res = await client.get("/api/v1/dashboard/summary", headers=viewer_headers)
    assert dash_res.status_code == 200
    dash = dash_res.json()
    assert dash["open_incidents"] == 0
    assert dash["events_24h"] >= 1
    assert len(dash["mitre_top_tactics"]) == (1 if langgraph else 0)
    if langgraph:
        expected_events = ["incident.created", "incident.created", "incident.closed"]
        if decision == "approved":
            expected_events.insert(1, "response_action.approved")
            assert deliveries[1]["response_action_id"] == action_id
        assert [item["event"] for item in deliveries] == expected_events
        assert {item["external_reference"] for item in runs_res.json()["items"]} == {
            str(number) for number in range(1, len(expected_events))
        }
