"""Tests for n8n workflow exports, webhook security, callbacks, idempotency, and lifecycle."""

from __future__ import annotations

import hashlib
import hmac
import json
import re
from datetime import UTC, datetime
from functools import partial
from pathlib import Path

import httpx
import pytest
from app.core.config import get_settings
from app.models.investigations import AuditLog
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import make_jwt

REPO_ROOT = Path(__file__).resolve().parents[3]
WORKFLOW_DIR = REPO_ROOT / "automation" / "workflows"
WORKFLOW_FILES = (
    "workflow_a_triage.json",
    "workflow_b_approval.json",
    "workflow_c_lifecycle.json",
)
FORBIDDEN_NODE_TYPES = {"n8n-nodes-base.executeCommand", "n8n-nodes-base.ssh"}
SECRET_PATTERNS = (
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{24,}\b"),
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----"),
)


def _sign(secret: str, body: bytes) -> str:
    return hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()


def _high_severity_alert(external_id: str, src_ip: str = "203.0.113.99") -> dict:
    # rule_level=14 -> 56 + malware_detection (+15) = 71 -> high severity
    return {
        "external_event_id": external_id,
        "timestamp": datetime.now(UTC).isoformat(),
        "rule": {
            "id": "87105",
            "level": 14,
            "description": "Malware execution detected on host",
            "groups": ["malware", "rootcheck"],
        },
        "agent": {"id": "007", "name": "app-server-01", "ip": "192.0.2.50"},
        "data": {"srcip": src_ip, "srcuser": "svc-app"},
    }


def _medium_alert(external_id: str, src_ip: str = "203.0.113.55") -> dict:
    # rule_level=10 -> 40 -> medium severity
    return {
        "external_event_id": external_id,
        "timestamp": datetime.now(UTC).isoformat(),
        "rule": {
            "id": "5710",
            "level": 10,
            "description": "SSH authentication failed",
            "groups": ["syslog", "sshd", "authentication_failed"],
        },
        "agent": {"id": "001", "name": "linux-server-01", "ip": "192.0.2.10"},
        "data": {"srcip": src_ip, "srcuser": "admin"},
    }


@pytest.mark.parametrize("filename", WORKFLOW_FILES)
def test_n8n_workflow_json_structure_and_safety(filename: str) -> None:
    path = WORKFLOW_DIR / filename
    assert path.is_file(), f"Missing workflow export: {path}"
    raw_text = path.read_text(encoding="utf-8")
    for pattern in SECRET_PATTERNS:
        assert not pattern.search(raw_text), f"Potential secret found in {filename}"

    data = json.loads(raw_text)
    for key in ("name", "nodes", "connections", "settings", "versionId", "id"):
        assert key in data, f"Missing top-level n8n export key '{key}' in {filename}"

    nodes = data["nodes"]
    assert isinstance(nodes, list) and len(nodes) >= 5
    node_names = [n["name"] for n in nodes]
    node_ids = [n["id"] for n in nodes]
    assert len(set(node_names)) == len(nodes), "Duplicate node names"
    assert len(set(node_ids)) == len(nodes), "Duplicate node IDs"

    for node in nodes:
        assert node["type"] not in FORBIDDEN_NODE_TYPES, f"Forbidden node type {node['type']}"
        if node["type"] == "n8n-nodes-base.webhook":
            assert node.get("webhookId"), "Webhook node must define webhookId for n8n Cloud"
            expected_path = filename.removesuffix(".json")
            assert node["parameters"]["path"] == expected_path

    name_set = set(node_names)
    for src, targets in data["connections"].items():
        assert src in name_set, f"Connection source '{src}' not in nodes"
        for branch in targets.get("main", []):
            for edge in branch:
                assert edge["node"] in name_set, f"Connection target '{edge['node']}' not in nodes"


@pytest.mark.asyncio
async def test_automation_callback_auth_validation_and_idempotency(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    settings = get_settings()
    wazuh_headers = {"X-Wazuh-API-Key": settings.wazuh_ingest_api_key}
    analyst_headers = {"Authorization": f"Bearer {make_jwt('analyst')}"}
    viewer_headers = {"Authorization": f"Bearer {make_jwt('viewer')}"}

    ingest = await client.post(
        "/api/v1/integrations/wazuh/alerts",
        json=_high_severity_alert("cb-auth-1"),
        headers=wazuh_headers,
    )
    assert ingest.status_code == 201
    incident_id = ingest.json()["incident_id"]
    key = f"incident-created-{incident_id}"

    cb_payload = {
        "idempotency_key": key,
        "incident_id": incident_id,
        "workflow_name": "workflow_a_triage",
        "status": "succeeded",
        "external_reference": "https://github.com/magic-mina1/SentinelX-AI/issues/101",
        "response_payload": {"github_issue_number": 101, "notification": {"sent": True}},
    }
    raw_body = json.dumps(cb_payload).encode("utf-8")

    # 1. Missing authentication -> 401
    unauth = await client.post("/api/v1/automation/callback", content=raw_body)
    assert unauth.status_code == 401

    # 2. Invalid X-N8N-Signature must fail even if Bearer secret is present -> 401
    bad_sig = await client.post(
        "/api/v1/automation/callback",
        content=raw_body,
        headers={
            "Content-Type": "application/json",
            "X-N8N-Signature": "0" * 64,
            "Authorization": f"Bearer {settings.n8n_webhook_secret}",
        },
    )
    assert bad_sig.status_code == 401

    # 3. Valid X-N8N-Signature -> 200 OK updates automation_runs & audit_logs
    ok = await client.post(
        "/api/v1/automation/callback",
        content=raw_body,
        headers={
            "Content-Type": "application/json",
            "X-N8N-Signature": _sign(settings.n8n_webhook_secret, raw_body),
        },
    )
    assert ok.status_code == 200
    body = ok.json()
    assert body["status"] == "succeeded"
    assert body["external_reference"] == "https://github.com/magic-mina1/SentinelX-AI/issues/101"

    # 4. Query by idempotency_key returns the updated run
    runs_res = await client.get(
        "/api/v1/automation/runs",
        params={"idempotency_key": key},
        headers=viewer_headers,
    )
    assert runs_res.status_code == 200
    assert runs_res.json()["total"] == 1
    run = runs_res.json()["items"][0]
    assert run["external_reference"] == "https://github.com/magic-mina1/SentinelX-AI/issues/101"
    assert run["completed_at"] is not None
    assert run["response_payload"]["callback_received"] is True

    # 5. Conflicting idempotency_key for another workflow -> 409 IDEMPOTENCY_CONFLICT
    conflict_payload = {**cb_payload, "workflow_name": "workflow_b_approval"}
    conflict_body = json.dumps(conflict_payload).encode("utf-8")
    conflict = await client.post(
        "/api/v1/automation/callback",
        content=conflict_body,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {settings.n8n_webhook_secret}",
        },
    )
    assert conflict.status_code == 409

    # 6. Failed execution status via X-SentinelX-Webhook-Key is recorded cleanly
    failed_payload = {
        "idempotency_key": f"manual-fail-{incident_id}",
        "incident_id": incident_id,
        "workflow_name": "workflow_a_triage",
        "status": "failed",
        "error_message": "GitHub API returned 503",
        "response_payload": {"stage": "create_github_issue"},
    }
    fail_res = await client.post(
        "/api/v1/automation/callback",
        json=failed_payload,
        headers={"X-SentinelX-Webhook-Key": settings.n8n_webhook_secret},
    )
    assert fail_res.status_code == 200
    assert fail_res.json()["status"] == "failed"

    # Confirm audit logs captured both succeeded and failed callbacks
    audit_rows = (
        (await db_session.execute(select(AuditLog).where(AuditLog.resource_type == "automation_run")))
        .scalars()
        .all()
    )
    actions = {row.action for row in audit_rows}
    assert {"automation.succeeded", "automation.failed"}.issubset(actions)

    # 7. Invalid status in callback -> 422
    invalid_res = await client.post(
        "/api/v1/automation/callback",
        json={**failed_payload, "status": "unknown_status"},
        headers={"X-SentinelX-Webhook-Key": settings.n8n_webhook_secret},
    )
    assert invalid_res.status_code == 422
    assert analyst_headers  # silence unused check


@pytest.mark.asyncio
async def test_escalation_and_lifecycle_contain_and_close_flow(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = get_settings()
    deliveries: list[dict] = []

    def receive_n8n(request: httpx.Request) -> httpx.Response:
        sig = _sign(settings.n8n_webhook_secret, request.content)
        assert request.headers["X-N8N-Signature"] == sig
        assert request.headers["Authorization"] == f"Bearer {settings.n8n_webhook_secret}"
        assert request.headers["X-SentinelX-Webhook-Key"] == settings.n8n_webhook_secret
        payload = json.loads(request.content)
        deliveries.append(payload)
        issue_url = "https://github.com/magic-mina1/SentinelX-AI/issues/202"
        return httpx.Response(
            200, json={"execution_id": f"exec-{len(deliveries)}", "external_reference": issue_url}
        )

    monkeypatch.setattr(settings, "n8n_webhook_base_url", "https://n8n.test/webhook")
    monkeypatch.setattr(
        httpx, "AsyncClient", partial(AsyncClient, transport=httpx.MockTransport(receive_n8n))
    )

    wazuh_headers = {"X-Wazuh-API-Key": settings.wazuh_ingest_api_key}
    analyst_headers = {"Authorization": f"Bearer {make_jwt('analyst')}"}
    viewer_headers = {"Authorization": f"Bearer {make_jwt('viewer')}"}

    # 1. Medium alert creates medium incident -> Workflow A delivered with severity=medium
    res1 = await client.post(
        "/api/v1/integrations/wazuh/alerts",
        json=_medium_alert("esc-1", src_ip="198.51.100.44"),
        headers=wazuh_headers,
    )
    assert res1.status_code == 201
    incident_id = res1.json()["incident_id"]
    assert deliveries[-1]["workflow_name"] == "workflow_a_triage"
    assert deliveries[-1]["severity"] == "medium"

    # 2. High severity alert on same IP escalates incident -> triggers incident-escalated-{id}
    res2 = await client.post(
        "/api/v1/integrations/wazuh/alerts",
        json=_high_severity_alert("esc-2", src_ip="198.51.100.44"),
        headers=wazuh_headers,
    )
    assert res2.status_code == 201
    assert res2.json()["incident_id"] == incident_id
    assert len(deliveries) == 2
    assert deliveries[-1]["idempotency_key"] == f"incident-escalated-{incident_id}"
    assert deliveries[-1]["severity"] in {"high", "critical"}

    # 3. Workflow C cannot be triggered while incident is still open
    open_lifecycle = await client.post(
        "/api/v1/automation/trigger",
        json={
            "incident_id": incident_id,
            "workflow_name": "workflow_c_lifecycle",
            "idempotency_key": f"premature-{incident_id}",
        },
        headers=analyst_headers,
    )
    assert open_lifecycle.status_code == 409

    # 4. Viewer cannot contain incident
    viewer_contain = await client.post(
        f"/api/v1/incidents/{incident_id}/contain",
        json={"containment_note": "Host isolated"},
        headers=viewer_headers,
    )
    assert viewer_contain.status_code == 403

    # 5. Analyst contains incident -> status=contained + Workflow C triggered with external_reference
    contain_res = await client.post(
        f"/api/v1/incidents/{incident_id}/contain",
        json={"containment_note": "Blocked C2 egress at perimeter"},
        headers=analyst_headers,
    )
    assert contain_res.status_code == 200
    assert contain_res.json()["status"] == "contained"
    assert deliveries[-1]["workflow_name"] == "workflow_c_lifecycle"
    assert deliveries[-1]["event"] == "incident.contained"
    assert deliveries[-1]["status"] == "contained"
    assert deliveries[-1]["idempotency_key"] == f"contain-{incident_id}"
    assert deliveries[-1]["external_reference"] == "https://github.com/magic-mina1/SentinelX-AI/issues/202"

    # 6. Analyst closes contained incident -> status=closed + Workflow C triggered
    close_res = await client.post(
        f"/api/v1/incidents/{incident_id}/close",
        json={"resolution_note": "Malware quarantined and host verified clean."},
        headers=analyst_headers,
    )
    assert close_res.status_code == 200
    assert close_res.json()["status"] == "closed"
    assert deliveries[-1]["workflow_name"] == "workflow_c_lifecycle"
    assert deliveries[-1]["event"] == "incident.closed"
    assert deliveries[-1]["status"] == "closed"
    assert deliveries[-1]["idempotency_key"] == f"close-{incident_id}"


@pytest.mark.asyncio
async def test_workflow_b_approval_payload_includes_decision_and_approver(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    settings = get_settings()
    deliveries: list[dict] = []

    def receive_n8n(request: httpx.Request) -> httpx.Response:
        deliveries.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "execution_id": f"exec-{len(deliveries)}",
                "external_reference": "https://github.com/magic-mina1/SentinelX-AI/issues/303",
            },
        )

    monkeypatch.setattr(settings, "investigation_agent_registry", "ai.mocks:build_mock_registry")
    monkeypatch.setattr(settings, "investigation_checkpoint_path", str(tmp_path / "cp.db"))
    monkeypatch.setattr(settings, "n8n_webhook_base_url", "https://n8n.test/webhook")
    monkeypatch.setattr(
        httpx, "AsyncClient", partial(AsyncClient, transport=httpx.MockTransport(receive_n8n))
    )

    wazuh_headers = {"X-Wazuh-API-Key": settings.wazuh_ingest_api_key}
    approver_id = "00000000-0000-0000-0000-0000000000b2"
    analyst_headers = {"Authorization": f"Bearer {make_jwt('analyst', approver_id)}"}

    ingest = await client.post(
        "/api/v1/integrations/wazuh/alerts",
        json=_high_severity_alert("wf-b-1", src_ip="203.0.113.10"),
        headers=wazuh_headers,
    )
    assert ingest.status_code == 201
    incident_id = ingest.json()["incident_id"]

    ingest2 = await client.post(
        "/api/v1/integrations/wazuh/alerts",
        json=_high_severity_alert("wf-b-2", src_ip="203.0.113.10"),
        headers=wazuh_headers,
    )
    assert ingest2.status_code == 201
    assert ingest2.json()["incident_id"] == incident_id

    inv = await client.post(f"/api/v1/incidents/{incident_id}/investigate", headers=analyst_headers)
    assert inv.status_code == 202
    await client.get(inv.json()["stream_url"], headers=analyst_headers)

    detail = (
        await client.get(f"/api/v1/investigations/{inv.json()['investigation_id']}", headers=analyst_headers)
    ).json()
    action_id = detail["response_actions"][0]["id"]

    app_res = await client.post(
        f"/api/v1/incidents/{incident_id}/approvals",
        json={"action_id": action_id, "decision": "approved", "comment": "Approved by Team 3"},
        headers=analyst_headers,
    )
    assert app_res.status_code == 200

    wf_b_deliveries = [d for d in deliveries if d["workflow_name"] == "workflow_b_approval"]
    assert len(wf_b_deliveries) == 1
    wf_b = wf_b_deliveries[0]
    assert wf_b["decision"] == "approved"
    assert wf_b["approved_by"] == approver_id
    assert wf_b["response_action_id"] == action_id
    assert wf_b["idempotency_key"] == f"approval-{action_id}"
    assert wf_b["approval_comment"] == "Approved by Team 3"


@pytest.mark.asyncio
async def test_workflow_b_rejected_decision_does_not_trigger_n8n(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    settings = get_settings()
    deliveries: list[dict] = []

    def receive_n8n(request: httpx.Request) -> httpx.Response:
        deliveries.append(json.loads(request.content))
        return httpx.Response(200, json={"execution_id": str(len(deliveries))})

    monkeypatch.setattr(settings, "investigation_agent_registry", "")
    monkeypatch.setattr(settings, "n8n_webhook_base_url", "https://n8n.test/webhook")
    monkeypatch.setattr(
        httpx, "AsyncClient", partial(AsyncClient, transport=httpx.MockTransport(receive_n8n))
    )

    wazuh_headers = {"X-Wazuh-API-Key": settings.wazuh_ingest_api_key}
    analyst_headers = {"Authorization": f"Bearer {make_jwt('analyst')}"}

    ingest = await client.post(
        "/api/v1/integrations/wazuh/alerts",
        json=_high_severity_alert("wf-b-rej-1", src_ip="203.0.113.11"),
        headers=wazuh_headers,
    )
    incident_id = ingest.json()["incident_id"]

    inv = await client.post(f"/api/v1/incidents/{incident_id}/investigate", headers=analyst_headers)
    await client.get(inv.json()["stream_url"], headers=analyst_headers)
    detail = (
        await client.get(f"/api/v1/investigations/{inv.json()['investigation_id']}", headers=analyst_headers)
    ).json()
    action_id = detail["response_actions"][0]["id"]

    # Rejecting decision must NOT trigger workflow_b_approval
    rej = await client.post(
        f"/api/v1/incidents/{incident_id}/approvals",
        json={"action_id": action_id, "decision": "rejected", "comment": "False positive"},
        headers=analyst_headers,
    )
    assert rej.status_code == 200
    assert rej.json()["approval_status"] == "rejected"
    assert all(d["workflow_name"] != "workflow_b_approval" for d in deliveries)

    # Manual trigger for rejected action must be blocked with 409 APPROVAL_REQUIRED
    manual = await client.post(
        "/api/v1/automation/trigger",
        json={
            "incident_id": incident_id,
            "workflow_name": "workflow_b_approval",
            "response_action_id": action_id,
            "idempotency_key": f"manual-rej-{action_id}",
        },
        headers=analyst_headers,
    )
    assert manual.status_code == 409
