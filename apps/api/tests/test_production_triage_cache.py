"""Production wiring for the Log Analyst triage cache and burst compression.

Offline only: deterministic fake LLMs, no provider network calls, no secrets.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import SecretStr, ValidationError

from ai.agents.log_analyst import LogAnalystAgent, validate_log_analyst_references
from ai.schemas.outputs import AgentInput, EventContext, EvidenceItem, LogAnalystOutput
from ai.triage_cache import TriageResponseCache

from app.core.config import Settings
from app.integrations.production_agent_registry import (
    GroundedLogAnalyst,
    build_production_agent_registry,
    build_registry,
    clear_shared_triage_cache,
)

ROOT = Path(__file__).resolve().parents[3]
CACHE_ENV_VARS = (
    "LOG_ANALYST_CACHE_ENABLED",
    "LOG_ANALYST_CACHE_TTL_SECONDS",
    "LOG_ANALYST_CACHE_MAX_ENTRIES",
    "LOG_ANALYST_BURST_THRESHOLD",
)


# ---------------------------------------------------------------------------
# Fixtures and helpers
# ---------------------------------------------------------------------------


def clean_settings(**overrides: Any) -> Settings:
    """Settings isolated from any local ``.env`` file."""

    base: dict[str, Any] = {
        "app_env": "test",
        "llm_api_key": SecretStr("test-provider-key"),
        "llm_provider": "openai",
        "llm_base_url": "https://api.openai.com/v1",
        "llm_model": "test-model",
    }
    base.update(overrides)
    return Settings(_env_file=None, **base)


def make_event(
    event_id: str,
    *,
    occurred_at: str = "2026-12-02T14:01:10Z",
    src_ip: str = "198.51.100.42",
    rule_description: str = "sshd: authentication failure",
) -> EventContext:
    return EventContext.model_validate(
        {
            "id": event_id,
            "occurred_at": occurred_at,
            "event_category": "authentication_failure",
            "rule_id": "5710",
            "rule_level": 10,
            "rule_description": rule_description,
            "agent_id": "001",
            "agent_name": "web-prod-01",
            "src_ip": src_ip,
            "dst_ip": "192.0.2.10",
            "username": "root",
        }
    )


def make_evidence(evidence_id: str, event_id: str) -> EvidenceItem:
    return EvidenceItem(
        id=evidence_id,
        event_id=event_id,
        evidence_type="security_event",
        description="failed SSH authentication",
        artifact_data={"src_ip": "198.51.100.42"},
    )


def make_input(prefix: str, count: int = 3, incident_id: str | None = None) -> AgentInput:
    events = [make_event(f"{prefix}-evt-{index + 1}") for index in range(count)]
    evidence = [
        make_evidence(f"{prefix}-ref-{index + 1}", event.id) for index, event in enumerate(events)
    ]
    return AgentInput(
        incident_id=incident_id or f"inc-{prefix}",
        events=events,
        evidence=evidence,
        prior_outputs={},
    )


def output_json(agent_input: AgentInput, summary: str = "Failed SSH logins.") -> str:
    return json.dumps(
        {
            "agent": "log_analyst",
            "event_classifications": [
                {
                    "event_id": event.id,
                    "classification": "authentication_failure",
                    "reason": "grounded in the supplied telemetry",
                    "evidence_ids": [item.id],
                    "confidence": 0.9,
                }
                for event, item in zip(agent_input.events, agent_input.evidence)
            ],
            "summary": summary,
            "uncertainties": [],
        }
    )


class CountingLLM:
    """Deterministic fake that records invocations and prompts."""

    model_name = "counting-fake"

    def __init__(self, payload: str | list[str]) -> None:
        self.payloads = payload if isinstance(payload, list) else [payload]
        self.calls = 0
        self.prompts: list[str] = []

    def invoke(self, prompt: str) -> str:
        self.prompts.append(prompt)
        index = min(self.calls, len(self.payloads) - 1)
        self.calls += 1
        return self.payloads[index]


# ---------------------------------------------------------------------------
# 1. Settings and environment template
# ---------------------------------------------------------------------------


def test_cache_settings_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in CACHE_ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    settings = Settings(_env_file=None)
    assert settings.log_analyst_cache_enabled is True
    assert settings.log_analyst_cache_ttl_seconds == 600
    assert settings.log_analyst_cache_max_entries == 256
    assert settings.log_analyst_burst_threshold == 3


def test_cache_settings_can_be_overridden_from_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LOG_ANALYST_CACHE_ENABLED", "false")
    monkeypatch.setenv("LOG_ANALYST_CACHE_TTL_SECONDS", "120")
    monkeypatch.setenv("LOG_ANALYST_CACHE_MAX_ENTRIES", "32")
    monkeypatch.setenv("LOG_ANALYST_BURST_THRESHOLD", "5")

    settings = Settings(_env_file=None)
    assert settings.log_analyst_cache_enabled is False
    assert settings.log_analyst_cache_ttl_seconds == 120
    assert settings.log_analyst_cache_max_entries == 32
    assert settings.log_analyst_burst_threshold == 5


@pytest.mark.parametrize(
    "overrides",
    [
        {"log_analyst_cache_ttl_seconds": 0},
        {"log_analyst_cache_ttl_seconds": -1},
        {"log_analyst_cache_max_entries": 0},
        {"log_analyst_cache_max_entries": -5},
        {"log_analyst_burst_threshold": 0},
        {"log_analyst_burst_threshold": -2},
    ],
)
def test_cache_settings_reject_non_positive_bounds(overrides: dict[str, int]) -> None:
    with pytest.raises(ValidationError):
        clean_settings(**overrides)


def test_env_template_documents_all_four_variables() -> None:
    text = (ROOT / ".env.example").read_text(encoding="utf-8")
    for name in CACHE_ENV_VARS:
        assert name in text, name
    assert "LOG_ANALYST_CACHE_TTL_SECONDS=600" in text
    assert "LOG_ANALYST_CACHE_MAX_ENTRIES=256" in text
    assert "LOG_ANALYST_BURST_THRESHOLD=3" in text


# ---------------------------------------------------------------------------
# 2. Production registry wiring
# ---------------------------------------------------------------------------


def test_registry_wires_enabled_cache_and_burst_threshold() -> None:
    clear_shared_triage_cache()
    settings = clean_settings(
        log_analyst_cache_enabled=True,
        log_analyst_cache_ttl_seconds=321,
        log_analyst_cache_max_entries=11,
        log_analyst_burst_threshold=5,
    )
    agent = build_registry(settings=settings).get("log_analyst")

    assert isinstance(agent, GroundedLogAnalyst)
    assert isinstance(agent, LogAnalystAgent)
    assert isinstance(agent.cache, TriageResponseCache)
    assert agent.cache.ttl_seconds == 321
    assert agent.cache.max_entries == 11
    assert agent.burst_threshold == 5
    assert agent.max_retries == 0


def test_registry_disables_cache_without_changing_the_agent_type() -> None:
    clear_shared_triage_cache()
    settings = clean_settings(log_analyst_cache_enabled=False, log_analyst_burst_threshold=7)
    agent = build_registry(settings=settings).get("log_analyst")

    assert isinstance(agent, GroundedLogAnalyst)
    assert agent.cache is None
    assert agent.burst_threshold == 7
    assert agent.triage_cache_stats() == {"enabled": False}


def test_registry_alias_matches_the_documented_name() -> None:
    assert build_production_agent_registry is build_registry


def test_registry_rebuilds_share_one_process_wide_cache(monkeypatch: pytest.MonkeyPatch) -> None:
    # The factory is invoked per investigation, so rebuilds must reuse the cache
    # or no request would ever observe a cross-investigation hit.
    clear_shared_triage_cache()
    settings = clean_settings(log_analyst_cache_ttl_seconds=60, log_analyst_cache_max_entries=8)
    monkeypatch.setattr(
        "app.integrations.production_agent_registry.build_llm_client",
        lambda _settings: CountingLLM("{}"),
    )

    first = build_registry(settings=settings).get("log_analyst")
    second = build_registry(settings=settings).get("log_analyst")

    assert first is not second
    assert first.cache is not None
    assert first.cache is second.cache
    first.cache.set("probe", {"cached": True})
    entry = second.cache.get("probe")
    assert entry is not None
    assert entry.output == {"cached": True}


def test_disabled_cache_reports_disabled_run_metrics() -> None:
    agent_input = make_input("disabled")
    llm = CountingLLM(output_json(agent_input))
    agent = GroundedLogAnalyst(llm=llm, max_retries=0, cache=None)

    agent.analyze(agent_input)

    assert llm.calls == 1
    assert agent.last_run_metrics is not None
    assert agent.last_run_metrics.cache_status == "disabled"


# ---------------------------------------------------------------------------
# 3. Cache hit and ID rebinding across distinct incidents
# ---------------------------------------------------------------------------


def test_cache_hit_rebinds_ids_across_distinct_incidents() -> None:
    first = make_input("prod-a", incident_id="inc-prod-1")
    second = make_input("prod-b", incident_id="inc-prod-2")
    llm = CountingLLM(output_json(first))
    agent = GroundedLogAnalyst(
        llm=llm, max_retries=0, cache=TriageResponseCache(ttl_seconds=600, max_entries=16)
    )

    first_output = agent.analyze(first)
    assert llm.calls == 1
    assert agent.last_run_metrics is not None
    assert agent.last_run_metrics.cache_status == "miss"
    assert agent.last_run_metrics.incident_id == "inc-prod-1"
    assert [item.event_id for item in first_output.event_classifications] == [
        event.id for event in first.events
    ]

    second_output = agent.analyze(second)
    assert llm.calls == 1, "cache hit must not call the LLM"
    assert agent.last_run_metrics is not None
    assert agent.last_run_metrics.cache_status == "hit"
    assert agent.last_run_metrics.incident_id == "inc-prod-2"

    # Every cited ID is rebound to the *current* incident and validates strictly.
    assert [item.event_id for item in second_output.event_classifications] == [
        event.id for event in second.events
    ]
    assert [item.evidence_ids for item in second_output.event_classifications] == [
        [evidence.id] for evidence in second.evidence
    ]
    validate_log_analyst_references(second_output, second)
    assert isinstance(second_output, LogAnalystOutput)


# ---------------------------------------------------------------------------
# 4. Alert burst compression through the production agent
# ---------------------------------------------------------------------------


def test_production_agent_compresses_alert_flood() -> None:
    agent_input = make_input("burst", count=12)
    llm = CountingLLM(output_json(agent_input))
    agent = GroundedLogAnalyst(
        llm=llm, max_retries=0, cache=None, burst_threshold=3
    )

    output = agent.analyze(agent_input)

    assert llm.calls == 1
    assert 'burst_count="12"' in llm.prompts[0]
    assert "all_event_ids=" in llm.prompts[0]
    assert agent.last_run_metrics is not None
    assert agent.last_run_metrics.input_event_count == 12
    assert agent.last_run_metrics.compressed_event_count == 1
    validate_log_analyst_references(output, agent_input)
    assert {item.event_id for item in output.event_classifications} == {
        event.id for event in agent_input.events
    }


def test_burst_threshold_is_configurable_per_agent() -> None:
    agent_input = make_input("threshold", count=4)
    llm = CountingLLM(output_json(agent_input))
    agent = GroundedLogAnalyst(llm=llm, max_retries=0, cache=None, burst_threshold=4)

    agent.analyze(agent_input)

    assert 'burst_count="4"' not in llm.prompts[0]
    assert agent.last_run_metrics is not None
    assert agent.last_run_metrics.compressed_event_count == 4


# ---------------------------------------------------------------------------
# 5. Secret-free cache stats helper
# ---------------------------------------------------------------------------


def test_cache_stats_report_hits_misses_and_size_without_secrets() -> None:
    first = make_input("stats-a")
    second = make_input("stats-b")
    llm = CountingLLM(output_json(first))
    cache = TriageResponseCache(ttl_seconds=123, max_entries=7)
    agent = GroundedLogAnalyst(llm=llm, max_retries=0, cache=cache)

    initial = agent.triage_cache_stats()
    assert initial == {
        "enabled": True,
        "ttl_seconds": 123,
        "max_entries": 7,
        "size": 0,
        "hits": 0,
        "misses": 0,
        "evictions": 0,
        "expirations": 0,
    }

    agent.analyze(first)
    agent.analyze(second)
    stats = agent.triage_cache_stats()

    assert stats["enabled"] is True
    assert stats["size"] == 1
    assert stats["hits"] == 1
    assert stats["misses"] == 1
    assert stats["evictions"] == 0
    assert set(stats) == {
        "enabled",
        "ttl_seconds",
        "max_entries",
        "size",
        "hits",
        "misses",
        "evictions",
        "expirations",
    }
    # Counters are primitives only: no prompts, payloads, keys or IDs.
    assert all(isinstance(value, (bool, int)) for value in stats.values())
    serialized = json.dumps(stats)
    assert "test-provider-key" not in serialized
    assert "stats-a" not in serialized


def test_cache_stats_disabled_is_minimal_and_secret_free() -> None:
    agent = GroundedLogAnalyst(llm=CountingLLM("{}"), max_retries=0, cache=None)
    assert agent.triage_cache_stats() == {"enabled": False}
