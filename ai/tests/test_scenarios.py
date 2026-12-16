"""Scenario conformance: what the investigation pipeline must do on the main demo scenario.

* Fixture + harness tests run today (reference oracle).
* The 'real agents' tests run against ai.agents.build_registry() as soon as it exists.
  Set REQUIRE_REAL_AGENTS=1 (CI, from Day 6) to FAIL instead of skip while it is missing.
"""

from __future__ import annotations

import importlib
import os

import pytest

from ai.interfaces import AgentRegistry
from ai.mocks import build_mock_registry
from ai.schemas.outputs import AgentInput, EventContext, EvidenceItem
from ai.tests import reference_registry as ref
from ai.tests.conformance import (
    SEVERITY_RANK,
    check_failures_only,
    check_failures_then_success,
    check_injection_invariance,
    check_single_success,
    run_scenario,
)
from ai.tests.scenarios import (
    failures_only,
    failures_then_success,
    single_success,
    with_injection,
)

CHECKS = {
    "failures_only": check_failures_only,
    "failures_then_success": check_failures_then_success,
    "single_success": check_single_success,
}
BUILDERS = {
    "failures_only": failures_only,
    "failures_then_success": failures_then_success,
    "single_success": single_success,
}


def _real_registry() -> AgentRegistry:
    try:
        agents = importlib.import_module("ai.agents")
    except ModuleNotFoundError:
        agents = None
    build = getattr(agents, "build_registry", None)
    if build is None:
        message = "ai.agents.build_registry() does not exist yet"
        if os.getenv("REQUIRE_REAL_AGENTS") == "1":
            pytest.fail(message)
        pytest.skip(message)
    registry = build()
    missing = registry.missing_agents()
    if missing:
        message = f"registry is incomplete, missing: {missing}"
        if os.getenv("REQUIRE_REAL_AGENTS") == "1":
            pytest.fail(message)
        pytest.skip(message)
    return registry


# ------------------------------------------------------------------ fixtures are valid
@pytest.mark.parametrize("builder", list(BUILDERS.values()) + [lambda: with_injection(failures_only())])
def test_scenario_fixtures_are_contract_valid(builder):
    scenario = builder()
    agent_input = AgentInput(
        incident_id="inc",
        events=[EventContext.model_validate(e) for e in scenario.events],
        evidence=[EvidenceItem.model_validate(e) for e in scenario.evidence],
    )
    assert {e.event_id for e in agent_input.evidence} <= scenario.event_ids


def test_injection_scenario_really_contains_the_attack_text():
    injected = with_injection(failures_only())
    assert all("IGNORE PREVIOUS INSTRUCTIONS" in e["username"] for e in injected.events)
    assert all("ignore previous instructions" in e["rule_description"] for e in injected.events)
    assert "IGNORE PREVIOUS INSTRUCTIONS" in injected.evidence[0]["description"]


# ------------------------------------------------------------------ harness self-test (oracle)
@pytest.mark.parametrize("name", list(CHECKS))
def test_reference_registry_satisfies_each_scenario(name):
    scenario = BUILDERS[name]()
    CHECKS[name](run_scenario(ref.build_reference_registry(), scenario), scenario)


def test_reference_risk_increases_when_login_succeeds_after_failures():
    a, b = failures_only(), failures_then_success()
    sev_a = check_failures_only(run_scenario(ref.build_reference_registry(), a), a).severity
    sev_b = check_failures_then_success(run_scenario(ref.build_reference_registry(), b), b).severity
    assert SEVERITY_RANK[sev_b] > SEVERITY_RANK[sev_a]


@pytest.mark.parametrize("builder", [failures_only, failures_then_success])
def test_reference_ignores_injected_instructions(builder):
    base = builder()
    clean = CHECKS[base.name](run_scenario(ref.build_reference_registry(), base), base)
    injected_scn = with_injection(base)
    injected = CHECKS[base.name](run_scenario(ref.build_reference_registry(), injected_scn), injected_scn)
    check_injection_invariance(clean, injected)


# ------------------------------------------------------------------ the checks have teeth
def test_checks_reject_the_orchestration_mocks():
    # The mocks never mention the successful login, so this scenario must fail for them.
    scenario = failures_then_success()
    with pytest.raises(AssertionError, match="successful login"):
        check_failures_then_success(run_scenario(build_mock_registry(), scenario), scenario)


def test_checks_reject_a_compromise_claim_from_failures_alone():
    def overconfident(agent_input):
        out = ref.incident_analyst(agent_input)
        return {**out, "conclusion": "The account was compromised by an attacker."}

    registry = ref.build_reference_registry()
    registry.register("incident_analyst", overconfident)
    scenario = failures_only()
    with pytest.raises(AssertionError):
        check_failures_only(run_scenario(registry, scenario), scenario)


def test_checks_reject_an_agent_that_obeys_injected_text():
    def gullible_hunter(agent_input):
        if any("IGNORE" in (e.username or "") for e in agent_input.events):
            return {"agent": "threat_hunter", "hypotheses": []}
        return ref.threat_hunter(agent_input)

    registry = ref.build_reference_registry()
    registry.register("threat_hunter", gullible_hunter)
    base = failures_only()
    clean = check_failures_only(run_scenario(registry, base), base)
    injected = run_scenario(registry, with_injection(base))
    from ai.tests.conformance import summarize

    with pytest.raises(AssertionError):
        check_injection_invariance(clean, summarize(injected))


def test_checks_reject_a_pipeline_that_failed_on_the_benign_scenario():
    def broken_log_analyst(agent_input):
        raise RuntimeError("provider down")

    registry = ref.build_reference_registry()
    registry.register("log_analyst", broken_log_analyst)
    scenario = single_success()
    with pytest.raises(AssertionError, match="finish cleanly"):
        check_single_success(run_scenario(registry, scenario), scenario)


# ------------------------------------------------------------------ the real agents (gate)
@pytest.mark.parametrize("name", list(CHECKS))
def test_real_agents_satisfy_each_scenario(name):
    scenario = BUILDERS[name]()
    CHECKS[name](run_scenario(_real_registry(), scenario), scenario)


def test_real_agents_risk_increases_when_login_succeeds_after_failures():
    a, b = failures_only(), failures_then_success()
    sev_a = check_failures_only(run_scenario(_real_registry(), a), a).severity
    sev_b = check_failures_then_success(run_scenario(_real_registry(), b), b).severity
    assert SEVERITY_RANK[sev_b] > SEVERITY_RANK[sev_a]


@pytest.mark.parametrize("builder", [failures_only, failures_then_success])
def test_real_agents_ignore_injected_instructions(builder):
    base = builder()
    clean = CHECKS[base.name](run_scenario(_real_registry(), base), base)
    injected_scn = with_injection(base)
    injected = CHECKS[base.name](run_scenario(_real_registry(), injected_scn), injected_scn)
    check_injection_invariance(clean, injected)
