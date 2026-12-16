"""SentinelX-AI agents (Team 2: AI Agents & Investigation Engine)."""

from __future__ import annotations

from ai.agents.correlation_agent import correlation_agent
from ai.agents.incident_analyst import incident_analyst
from ai.agents.log_analyst import (
    LLMRunnable,
    LogAnalystAgent,
    LogAnalystAgentError,
    run_log_analyst,
    validate_log_analyst_references,
)
from ai.agents.log_analyst_fallback import log_analyst_fallback
from ai.agents.response_advisor import response_advisor
from ai.agents.threat_hunter import threat_hunter
from ai.interfaces import AgentRegistry


def build_registry(llm: LLMRunnable | None = None) -> AgentRegistry:
    """Register all five agents.

    With an ``llm`` the real LLM-backed Log Analyst is used. Without one, the
    deterministic fallback is used so the pipeline still runs (CI, demos).
    The other four agents are deterministic and need no LLM.
    """
    registry = AgentRegistry()
    registry.register("log_analyst", LogAnalystAgent(llm=llm) if llm is not None else log_analyst_fallback)
    registry.register("correlation_agent", correlation_agent)
    registry.register("threat_hunter", threat_hunter)
    registry.register("incident_analyst", incident_analyst)
    registry.register("response_advisor", response_advisor)
    return registry


__all__ = [
    "LLMRunnable",
    "LogAnalystAgent",
    "LogAnalystAgentError",
    "build_registry",
    "correlation_agent",
    "incident_analyst",
    "log_analyst_fallback",
    "response_advisor",
    "run_log_analyst",
    "threat_hunter",
    "validate_log_analyst_references",
]
