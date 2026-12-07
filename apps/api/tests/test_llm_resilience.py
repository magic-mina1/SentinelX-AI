"""Offline tests for free-tier provider support and LLM retry/resilience."""
from __future__ import annotations

import httpx
import pytest
from pydantic import SecretStr

from ai.agents import LogAnalystAgent, LogAnalystAgentError
from ai.agents.log_analyst import run_log_analyst
from ai.llm_security import OPENAI_DEFAULT_BASE_URL, PROVIDER_PRESETS
from ai.tests.scenarios import failures_only

from app.core.config import Settings, get_settings
from app.integrations import production_agent_registry as reg
from app.integrations.production_agent_registry import (
    OpenAILogAnalystModel,
    build_llm_client,
    build_registry,
)

SECRET = "sk-test-SECRET-do-not-leak"
GROQ = PROVIDER_PRESETS["groq"]
OK_BODY = {"choices": [{"message": {"content": '{"ok": true}'}}]}


def _resp(status: int = 200, body=None, headers: dict | None = None) -> httpx.Response:
    return httpx.Response(
        status,
        json=OK_BODY if body is None else body,
        headers=headers,
        request=httpx.Request("POST", "https://x.test/chat/completions"),
    )


def _capture(monkeypatch, responses):
    calls = []

    def fake_post(url, **kwargs):
        calls.append({"url": url, **kwargs})
        item = responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    monkeypatch.setattr(reg.httpx, "post", fake_post)
    return calls


def _no_real_sleep(monkeypatch) -> list[float]:
    sleeps: list[float] = []
    monkeypatch.setattr(reg, "_sleep", sleeps.append)
    monkeypatch.setattr(reg, "_uniform", lambda _low, _high: 0.0)
    return sleeps


def _configure(monkeypatch, **values) -> Settings:
    settings = get_settings()
    for name, value in values.items():
        monkeypatch.setattr(settings, name, value)
    return settings


# ---------------------------------------------------------------- retry paths
def test_429_retries_with_exponential_backoff_then_succeeds(monkeypatch):
    sleeps = _no_real_sleep(monkeypatch)
    calls = _capture(monkeypatch, [_resp(429), _resp(429), _resp(200)])

    client = OpenAILogAnalystModel(
        SECRET,
        "primary-model",
        10,
        GROQ,
        max_retries=2,
        backoff_seconds=0.5,
        max_backoff_seconds=8,
    )
    assert client.invoke("p") == '{"ok": true}'
    assert [call["json"]["model"] for call in calls] == ["primary-model"] * 3
    assert sleeps == [0.5, 1.0]


@pytest.mark.parametrize("status", [502, 503, 504])
def test_transient_5xx_is_retried(monkeypatch, status):
    _no_real_sleep(monkeypatch)
    calls = _capture(monkeypatch, [_resp(status), _resp(200)])
    client = OpenAILogAnalystModel(SECRET, "m", 10, GROQ, max_retries=1)
    assert client.invoke("p") == '{"ok": true}'
    assert len(calls) == 2


def test_retry_after_header_is_honoured(monkeypatch):
    sleeps = _no_real_sleep(monkeypatch)
    _capture(monkeypatch, [_resp(429, headers={"Retry-After": "1.5"}), _resp(200)])
    client = OpenAILogAnalystModel(SECRET, "m", 10, GROQ, max_retries=1)
    assert client.invoke("p") == '{"ok": true}'
    assert sleeps == [1.5]


def test_retry_after_http_date_is_honoured(monkeypatch):
    from datetime import datetime, timedelta, timezone
    from email.utils import format_datetime

    sleeps = _no_real_sleep(monkeypatch)
    retry_at = format_datetime(datetime.now(timezone.utc) + timedelta(seconds=3), usegmt=True)
    _capture(monkeypatch, [_resp(429, headers={"Retry-After": retry_at}), _resp(200)])
    client = OpenAILogAnalystModel(SECRET, "m", 10, GROQ, max_retries=1)
    assert client.invoke("p") == '{"ok": true}'
    assert len(sleeps) == 1
    assert 0 <= sleeps[0] <= 3.1


def test_retry_after_beyond_deadline_fails_fast_without_sleeping(monkeypatch):
    sleeps = _no_real_sleep(monkeypatch)
    calls = _capture(monkeypatch, [_resp(429, headers={"Retry-After": "60"})])
    client = OpenAILogAnalystModel(SECRET, "m", 1.0, GROQ, max_retries=2)
    with pytest.raises(RuntimeError, match="429"):
        client.invoke("p")
    assert calls and sleeps == []


def test_fallback_model_is_used_after_primary_rate_limit(monkeypatch):
    sleeps = _no_real_sleep(monkeypatch)
    calls = _capture(monkeypatch, [_resp(429), _resp(429), _resp(200)])
    client = OpenAILogAnalystModel(
        SECRET,
        "primary-model",
        10,
        GROQ,
        fallback_model="fallback-model",
        max_retries=1,
    )
    assert client.invoke("p") == '{"ok": true}'
    assert [call["json"]["model"] for call in calls] == [
        "primary-model",
        "primary-model",
        "fallback-model",
    ]
    assert len(sleeps) == 1


def test_fallback_is_not_used_for_non_retryable_auth_failure(monkeypatch):
    _no_real_sleep(monkeypatch)
    calls = _capture(monkeypatch, [_resp(401, body={"error": "bad key"})])
    client = OpenAILogAnalystModel(
        SECRET, "primary-model", 10, GROQ, fallback_model="fallback-model", max_retries=2
    )
    with pytest.raises(RuntimeError) as exc:
        client.invoke("p")
    assert "401" in str(exc.value)
    assert SECRET not in str(exc.value)
    assert len(calls) == 1


def test_retry_exhaustion_reports_status_without_leaking_key(monkeypatch):
    _no_real_sleep(monkeypatch)
    calls = _capture(monkeypatch, [_resp(429), _resp(429)])
    client = OpenAILogAnalystModel(SECRET, "m", 10, GROQ, max_retries=1)
    with pytest.raises(RuntimeError) as exc:
        client.invoke("p")
    assert "429" in str(exc.value)
    assert SECRET not in str(exc.value)
    assert exc.value.__cause__ is None
    assert len(calls) == 2


def test_transient_connection_error_is_retried(monkeypatch):
    sleeps = _no_real_sleep(monkeypatch)
    calls = _capture(monkeypatch, [httpx.ConnectError(f"boom {SECRET}"), _resp(200)])
    client = OpenAILogAnalystModel(SECRET, "m", 10, GROQ, max_retries=1)
    assert client.invoke("p") == '{"ok": true}'
    assert len(calls) == 2
    assert sleeps == [0.5]


# ---------------------------------------------------------------- provider setup
def test_openrouter_preset_and_attribution_headers(monkeypatch):
    _no_real_sleep(monkeypatch)
    settings = _configure(
        monkeypatch,
        llm_api_key=SecretStr(SECRET),
        llm_provider="openrouter",
        llm_base_url=OPENAI_DEFAULT_BASE_URL,
        llm_model="vendor/free-model:free",
        llm_http_referer="https://sentinelx.example",
        llm_x_title="SentinelX AI",
        llm_max_retries=0,
    )
    calls = _capture(monkeypatch, [_resp(200)])
    client = build_llm_client(settings)
    assert client._url == PROVIDER_PRESETS["openrouter"] + "/chat/completions"
    assert client.invoke("p") == '{"ok": true}'
    headers = calls[0]["headers"]
    assert headers["Authorization"] == f"Bearer {SECRET}"
    assert headers["HTTP-Referer"] == "https://sentinelx.example"
    assert headers["X-Title"] == "SentinelX AI"
    assert "store" not in calls[0]["json"]


@pytest.mark.parametrize(
    ("provider", "preset"),
    [("groq", "groq"), ("gemini", "gemini"), ("github", "github")],
)
def test_free_tier_provider_presets_compose_one_chat_path(monkeypatch, provider, preset):
    _no_real_sleep(monkeypatch)
    settings = _configure(
        monkeypatch,
        llm_api_key=SecretStr(SECRET),
        llm_provider=provider,
        llm_base_url=OPENAI_DEFAULT_BASE_URL,
        llm_model="test-model",
        llm_http_referer="",
        llm_x_title="",
        llm_max_retries=0,
    )
    calls = _capture(monkeypatch, [_resp(200)])
    client = build_llm_client(settings)
    assert client._url == PROVIDER_PRESETS[preset].rstrip("/") + "/chat/completions"
    client.invoke("p")
    assert "store" not in calls[0]["json"]


def test_openai_still_sends_store_false(monkeypatch):
    _no_real_sleep(monkeypatch)
    settings = _configure(
        monkeypatch,
        llm_api_key=SecretStr(SECRET),
        llm_provider="openai",
        llm_base_url=OPENAI_DEFAULT_BASE_URL,
        llm_model="gpt-4o-mini",
        llm_http_referer="",
        llm_x_title="",
        llm_max_retries=0,
    )
    calls = _capture(monkeypatch, [_resp(200)])
    assert build_llm_client(settings).invoke("p") == '{"ok": true}'
    assert calls[0]["json"]["store"] is False
    assert "HTTP-Referer" not in calls[0]["headers"]


def test_attribution_headers_are_not_leaked_to_other_providers(monkeypatch):
    _no_real_sleep(monkeypatch)
    settings = _configure(
        monkeypatch,
        llm_api_key=SecretStr(SECRET),
        llm_provider="groq",
        llm_base_url=PROVIDER_PRESETS["groq"],
        llm_model="test-model",
        llm_http_referer="https://sentinelx.example",
        llm_x_title="SentinelX AI",
        llm_max_retries=0,
    )
    calls = _capture(monkeypatch, [_resp(200)])
    build_llm_client(settings).invoke("p")
    assert "HTTP-Referer" not in calls[0]["headers"]
    assert "X-Title" not in calls[0]["headers"]


def test_registry_wires_retry_and_fallback_settings(monkeypatch):
    settings = _configure(
        monkeypatch,
        llm_api_key=SecretStr(SECRET),
        llm_provider="groq",
        llm_base_url=PROVIDER_PRESETS["groq"],
        llm_model="primary",
        llm_fallback_model="fallback",
        llm_max_retries=3,
        llm_retry_backoff_seconds=0.25,
        llm_retry_max_backoff_seconds=2,
        llm_http_referer="",
        llm_x_title="",
    )
    agent = build_registry().get("log_analyst")
    assert isinstance(agent, LogAnalystAgent)
    assert agent.max_retries == 0  # transport retries live in the client
    assert agent.llm._max_retries == 3
    assert agent.llm._fallback_model == "fallback"
    assert agent.llm._backoff_seconds == 0.25
    assert agent.llm._max_backoff_seconds == 2


def test_client_rejects_metadata_ssrf_target_before_any_request(monkeypatch):
    calls = _capture(monkeypatch, [])
    with pytest.raises(ValueError) as exc:
        OpenAILogAnalystModel(
            SECRET,
            "m",
            5,
            "https://169.254.169.254/latest/meta-data",
        )
    assert SECRET not in str(exc.value)
    assert "169.254" not in str(exc.value)
    assert calls == []


# ---------------------------------------------------------------- redaction
class _LeakyLLM:
    _api_key = "custom-provider-token-1234567890"

    def invoke(self, prompt: str) -> str:
        raise RuntimeError(
            f"Authorization: Bearer {self._api_key} api_key={self._api_key} "
            f"request={prompt[:40]}"
        )


def test_agent_failure_redacts_provider_key_in_retry_error():
    scenario = failures_only()
    from ai.schemas.outputs import AgentInput, EventContext, EvidenceItem

    agent_input = AgentInput(
        incident_id="inc-redact",
        events=[EventContext.model_validate(event) for event in scenario.events],
        evidence=[EvidenceItem.model_validate(item) for item in scenario.evidence],
    )
    with pytest.raises(LogAnalystAgentError) as exc:
        LogAnalystAgent(llm=_LeakyLLM(), max_retries=0).analyze(agent_input)
    message = str(exc.value)
    assert _LeakyLLM._api_key not in message
    assert "[REDACTED]" in message


def test_node_errors_and_agent_errors_never_contain_provider_key():
    scenario = failures_only()
    state = {
        "incident_id": "inc-redact-node",
        "normalized_events": [dict(event) for event in scenario.events],
        "evidence_references": [dict(item) for item in scenario.evidence],
        "agent_errors": [],
        "errors": [],
    }
    result = run_log_analyst(state, llm=_LeakyLLM())
    serialized = str(result)
    assert _LeakyLLM._api_key not in serialized
    assert "[REDACTED]" in serialized
    assert result["agent_errors"][-1]["agent"] == "log_analyst"
    assert result["errors"][-1]["stage"] == "log_analyst"


def test_settings_expose_free_tier_resilience_knobs():
    settings = Settings(
        _env_file=None,
        app_env="test",
        llm_fallback_model="fallback",
        llm_retry_backoff_seconds=0.1,
        llm_retry_max_backoff_seconds=2,
        llm_http_referer="https://sentinelx.example",
        llm_x_title="SentinelX AI",
    )
    assert settings.llm_fallback_model == "fallback"
    assert settings.llm_retry_backoff_seconds == 0.1
    assert settings.llm_retry_max_backoff_seconds == 2
    assert settings.llm_http_referer == "https://sentinelx.example"
    assert settings.llm_x_title == "SentinelX AI"
