"""OpenAI-compatible LLM client: URL handling, request shape, and error hygiene (no real network)."""

import httpx
import pytest
from app.core.config import get_settings
from app.integrations import production_agent_registry as reg
from app.integrations.production_agent_registry import OpenAILogAnalystModel, build_registry
from pydantic import SecretStr

from ai.agents import LogAnalystAgent

GROQ = "https://api.groq.com/openai/v1"
OK_BODY = {"choices": [{"message": {"content": '{"ok": true}'}}]}
SECRET = "sk-test-SECRET-do-not-leak"


def _capture(monkeypatch, response):
    calls = {}

    def fake_post(url, **kwargs):
        calls["url"] = url
        calls.update(kwargs)
        if isinstance(response, Exception):
            raise response
        return response

    monkeypatch.setattr(reg.httpx, "post", fake_post)
    return calls


def _resp(status=200, body=None, text=None):
    request = httpx.Request("POST", "https://x.test/chat/completions")
    if text is not None:
        return httpx.Response(status, text=text, request=request)
    return httpx.Response(status, json=OK_BODY if body is None else body, request=request)


def test_default_is_openai_and_backward_compatible(monkeypatch):
    calls = _capture(monkeypatch, _resp())
    assert OpenAILogAnalystModel(SECRET, "gpt-4o-mini", 5).invoke("p") == '{"ok": true}'
    assert calls["url"] == "https://api.openai.com/v1/chat/completions"
    assert calls["json"]["store"] is False
    assert calls["json"]["response_format"] == {"type": "json_object"}
    assert calls["headers"]["Authorization"] == f"Bearer {SECRET}"
    assert calls["timeout"] == 5


@pytest.mark.parametrize("base", [GROQ, GROQ + "/", "  " + GROQ + "  "])
def test_groq_url_is_composed_once_and_store_is_not_sent(monkeypatch, base):
    calls = _capture(monkeypatch, _resp())
    OpenAILogAnalystModel(SECRET, "any-model", 5, base).invoke("p")
    assert calls["url"] == "https://api.groq.com/openai/v1/chat/completions"
    assert "store" not in calls["json"]
    assert calls["json"]["response_format"] == {"type": "json_object"}
    assert calls["json"]["model"] == "any-model"


@pytest.mark.parametrize(
    "bad",
    [
        "http://localhost:11434/v1",
        "ftp://example.com/v1",
        "https://",
        "api.groq.com/openai/v1",
        "",
        "https://user:topsecret@api.groq.com/openai/v1",
    ],
)
def test_non_https_or_credentialed_urls_are_rejected_without_echoing_them(bad):
    with pytest.raises(ValueError) as exc:
        OpenAILogAnalystModel(SECRET, "m", 5, bad)
    assert "topsecret" not in str(exc.value)
    assert SECRET not in str(exc.value)


def test_http_error_reports_status_only_never_key_or_body(monkeypatch):
    _capture(monkeypatch, _resp(401, text=f"invalid key {SECRET}"))
    with pytest.raises(RuntimeError) as exc:
        OpenAILogAnalystModel(SECRET, "m", 5, GROQ).invoke("p")
    assert "401" in str(exc.value)
    assert SECRET not in str(exc.value)
    assert exc.value.__cause__ is None


@pytest.mark.parametrize(
    "failure",
    [
        httpx.ReadTimeout("slow"),
        httpx.ConnectError(f"cannot connect with {SECRET}"),
        _resp(200, body={"unexpected": "shape"}),
        _resp(200, text="not json"),
        _resp(200, body={"choices": [{"message": {"content": "   "}}]}),
        _resp(200, body={"choices": [{"message": {"content": None}}]}),
    ],
)
def test_unusable_responses_become_generic_errors(monkeypatch, failure):
    _capture(monkeypatch, failure)
    with pytest.raises(RuntimeError) as exc:
        OpenAILogAnalystModel(SECRET, "m", 5, GROQ).invoke("p")
    assert SECRET not in str(exc.value)


def _configure(monkeypatch, **values):
    settings = get_settings()
    for name, value in values.items():
        monkeypatch.setattr(settings, name, value)


def test_registry_without_key_uses_the_deterministic_fallback(monkeypatch):
    _configure(monkeypatch, llm_api_key=None)
    agent = build_registry().get("log_analyst")
    assert not isinstance(agent, LogAnalystAgent)


def test_registry_ignores_placeholder_key(monkeypatch):
    _configure(monkeypatch, llm_api_key=SecretStr("replace-with-llm-provider-key"))
    assert not isinstance(build_registry().get("log_analyst"), LogAnalystAgent)


def test_registry_with_key_and_groq_base_url_enables_the_real_log_analyst(monkeypatch):
    _configure(
        monkeypatch,
        llm_api_key=SecretStr(SECRET),
        llm_provider="openai",
        llm_base_url=GROQ,
        llm_model="some-groq-model",
        llm_max_retries=1,
    )
    registry = build_registry()
    assert registry.missing_agents() == []
    agent = registry.get("log_analyst")
    assert isinstance(agent, LogAnalystAgent)
    assert agent.llm._url == "https://api.groq.com/openai/v1/chat/completions"
    assert agent.llm._model == "some-groq-model"
    assert agent.llm._is_openai is False


def test_registry_rejects_insecure_base_url_at_build_time(monkeypatch):
    _configure(
        monkeypatch,
        llm_api_key=SecretStr(SECRET),
        llm_provider="openai",
        llm_base_url="http://insecure.example/v1",
    )
    with pytest.raises(ValueError, match="https"):
        build_registry()


def test_registry_rejects_unknown_provider_without_leaking_the_key(monkeypatch):
    _configure(monkeypatch, llm_api_key=SecretStr(SECRET), llm_provider="somethingelse")
    with pytest.raises(ValueError) as exc:
        build_registry()
    assert SECRET not in str(exc.value)
