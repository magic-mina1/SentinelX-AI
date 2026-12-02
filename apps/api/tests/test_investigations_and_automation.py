"""End-to-end tests for investigations, SSE streaming, approvals, automation, close, and dashboard."""

from datetime import datetime, timezone

import pytest
from httpx import AsyncClient

from app.core.config import get_settings
from tests.conftest import make_jwt


@pytest.mark.asyncio
async def test_full_investigation_approval_and_close_flow(client: AsyncClient) -> None:
    wazuh_headers = {"X-Wazuh-API-Key": get_settings().wazuh_ingest_api_key}
    analyst_headers = {"Authorization": f"Bearer {make_jwt('analyst')}"}
    viewer_headers = {"Authorization": f"Bearer {make_jwt('viewer')}"}

    # 1. Ingest a Wazuh alert to create an incident
    ingest_res = await client.post(
        "/api/v1/integrations/wazuh/alerts",
        json={
            "external_event_id": "e2e-ssh-1",
            "timestamp": datetime.now(timezone.utc).isoformat(),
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

    # 2. Viewer cannot trigger investigation
    res_forbidden = await client.post(
        f"/api/v1/incidents/{incident_id}/investigate", headers=viewer_headers
    )
    assert res_forbidden.status_code == 403

    # 3. Analyst triggers investigation -> 202 Accepted
    inv_res = await client.post(
        f"/api/v1/incidents/{incident_id}/investigate", headers=analyst_headers
    )
    assert inv_res.status_code == 202
    investigation_id = inv_res.json()["investigation_id"]
    stream_url = inv_res.json()["stream_url"]

    # 4. Stream SSE checkpoints
    sse_res = await client.get(stream_url, headers=analyst_headers)
    assert sse_res.status_code == 200
    assert "event: investigation_started" in sse_res.text
    assert "event: agent_completed" not in sse_res.text
    assert "event: investigation_completed" in sse_res.text

    # 5. Fetch investigation detail
    detail_res = await client.get(
        f"/api/v1/investigations/{investigation_id}", headers=viewer_headers
    )
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert detail["status"] == "completed"
    assert detail["evidence_sufficient"] is False
    assert detail["limitations"]
    assert detail["agent_runs"] == []
    assert len(detail["evidence"]) == 1
    assert detail["attack_techniques"] == []
    assert len(detail["response_actions"]) == 1
    action_id = detail["response_actions"][0]["id"]

    # 6. Check incident evidence & timeline
    ev_res = await client.get(f"/api/v1/incidents/{incident_id}/evidence", headers=viewer_headers)
    assert ev_res.status_code == 200
    assert len(ev_res.json()["items"]) == 1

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

    # 7. Analyst approves proposed response action (triggers n8n dry-run)
    app_res = await client.post(
        f"/api/v1/incidents/{incident_id}/approvals",
        json={"action_id": action_id, "decision": "approved", "comment": "Verified brute force"},
        headers=analyst_headers,
    )
    assert app_res.status_code == 200
    assert app_res.json()["approval_status"] == "approved"

    replay = await client.post("/api/v1/automation/trigger", json=approval_trigger, headers=analyst_headers)
    assert replay.status_code == 202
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
    assert runs_res.json()["total"] == 3  # auto workflow_a_triage + workflow_b_approval + manual workflow_a_triage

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
    assert dash["mitre_top_tactics"] == []
