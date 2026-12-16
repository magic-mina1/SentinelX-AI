"""API-level proof that the production agent registry runs the real agents end to end."""

from datetime import UTC, datetime, timedelta

import pytest
from app.core.config import get_settings
from httpx import AsyncClient

from tests.conftest import make_jwt
from tests.test_wazuh_ingestion import _ssh_failed_alert

PRODUCTION_REGISTRY = "app.integrations.production_agent_registry:build_registry"
EXPECTED_AGENTS = {
    "log_analyst",
    "correlation_agent",
    "threat_hunter",
    "incident_analyst",
    "response_advisor",
}


@pytest.mark.asyncio
async def test_production_registry_investigates_brute_force_via_api(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "investigation_agent_registry", PRODUCTION_REGISTRY)
    # No LLM key: the deterministic Log Analyst fallback keeps this test reproducible.
    monkeypatch.setattr(settings, "llm_api_key", None)
    monkeypatch.setattr(settings, "investigation_checkpoint_path", str(tmp_path / "checkpoints.db"))
    wazuh = {"X-Wazuh-API-Key": settings.wazuh_ingest_api_key}
    analyst = {"Authorization": f"Bearer {make_jwt('analyst')}"}
    viewer = {"Authorization": f"Bearer {make_jwt('viewer')}"}

    # 4 failed SSH logins from one source: above the Threat Hunter T1110 minimum of 3.
    base = datetime.now(UTC) - timedelta(minutes=5)
    incident_ids = set()
    for i in range(4):
        ts = (base + timedelta(seconds=30 * i)).isoformat()
        res = await client.post(
            "/api/v1/integrations/wazuh/alerts",
            json=_ssh_failed_alert(f"real-ssh-{i}", ts, "203.0.113.77"),
            headers=wazuh,
        )
        assert res.status_code == 201, res.text
        incident_ids.add(res.json()["incident_id"])
    assert len(incident_ids) == 1, "all failures must correlate into one incident"
    incident_id = incident_ids.pop()

    inv = await client.post(f"/api/v1/incidents/{incident_id}/investigate", headers=analyst)
    assert inv.status_code == 202, inv.text
    investigation_id = inv.json()["investigation_id"]

    sse = await client.get(inv.json()["stream_url"], headers=analyst)
    assert sse.status_code == 200
    assert '"mode": "langgraph"' in sse.text, sse.text
    assert sse.text.count("event: agent_started") == 5, sse.text
    assert sse.text.count("event: agent_completed") == 5, sse.text
    assert "event: investigation_waiting_approval" in sse.text, sse.text

    detail_res = await client.get(f"/api/v1/investigations/{investigation_id}", headers=viewer)
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert detail["status"] == "partial", detail
    assert {run["agent_name"] for run in detail["agent_runs"]} == EXPECTED_AGENTS
    assert all(run["status"] == "completed" for run in detail["agent_runs"]), detail["agent_runs"]

    techniques = {t["technique_id"] for t in detail["attack_techniques"]}
    assert "T1110" in techniques, detail["attack_techniques"]
    assert "T1078" not in techniques, "failures only must not claim valid-account abuse"

    actions = detail["response_actions"]
    assert actions, "Response Advisor must propose at least one action"

    # The graph resumes only after every action is decided.
    for action in actions:
        res = await client.post(
            f"/api/v1/incidents/{incident_id}/approvals",
            json={"action_id": action["id"], "decision": "approved", "comment": "Lab test"},
            headers=analyst,
        )
        assert res.status_code == 200, res.text

    after = await client.get(f"/api/v1/investigations/{investigation_id}", headers=viewer)
    assert after.json()["status"] == "completed", after.json()
    assert after.json()["completed_at"] is not None
