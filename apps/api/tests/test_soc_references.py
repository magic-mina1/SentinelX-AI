import json

import httpx
from pydantic import SecretStr

from ai.mocks import mock_log_analyst
from ai.schemas.outputs import AgentInput
from ai.tests.scenarios import failures_then_success

from app.core.config import get_settings
from app.integrations.production_agent_registry import build_registry
from app.integrations.soc_references import retrieve_soc_references


def test_openai_agent_receives_reviewed_references(monkeypatch):
    scenario = failures_then_success()
    agent_input = AgentInput(incident_id="test", events=scenario.events, evidence=scenario.evidence)
    sample = mock_log_analyst(agent_input)
    settings = get_settings()
    monkeypatch.setattr(settings, "llm_api_key", SecretStr("test-key"))
    monkeypatch.setattr(settings, "llm_provider", "openai")
    monkeypatch.setattr(settings, "llm_base_url", "https://api.openai.com/v1")

    def respond(url, **kwargs):
        prompt = kwargs["json"]["messages"][0]["content"]
        assert "[mitre-t1110]" in prompt
        assert "[nist-ir]" in prompt
        assert "[sigma-rules]" in prompt
        assert "[mitre-cti]" in prompt
        assert "[hunt-reading]" in prompt
        assert "[ir-reading]" in prompt
        assert "[atomic-validation]" not in prompt
        assert "Use only telemetry evidence IDs in evidence_ids" in prompt
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={"choices": [{"message": {"content": json.dumps(sample)}}]},
        )

    monkeypatch.setattr(httpx, "post", respond)
    output = build_registry().get("log_analyst")(agent_input)
    assert output.event_classifications[0].evidence_ids == [scenario.evidence[0]["id"]]


def test_reference_selection_uses_normalized_categories():
    assert [item.id for item in retrieve_soc_references([None, "other"])] == ["nist-ir", "ir-reading"]
    execution_refs = retrieve_soc_references(["process_execution"])
    assert execution_refs[0].id == "atomic-validation"
    assert any(item.id == "sigma-rules" for item in execution_refs)
    assert all(item.url.startswith("https://") for item in execution_refs)
