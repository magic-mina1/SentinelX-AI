"""Assembles the production AgentRegistry used by the API.

Each owner adds ONE registration line for their agent (callable taking AgentInput and returning the
output model or dict). Until all five are registered, the full-pipeline scenario tests in
ai/tests/test_scenarios.py are skipped; they become mandatory once REQUIRE_REAL_AGENTS=1 is set in CI.
"""

from __future__ import annotations

from ai.interfaces import AgentRegistry


def build_registry() -> AgentRegistry:
    registry = AgentRegistry()
    # registry.register("log_analyst", ...)        # Anton
    # registry.register("correlation_agent", ...)  # owner: to be confirmed
    # registry.register("threat_hunter", ...)      # Armia
    # registry.register("incident_analyst", ...)   # owner: to be confirmed
    # registry.register("response_advisor", ...)   # Armia
    return registry
