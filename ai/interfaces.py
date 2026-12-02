"""
Agent dependency injection interfaces and registry for SentinelX AI orchestrator.

Teammates implement their own agent modules against these protocols and register
them with an ``AgentRegistry``. The orchestrator never embeds agent business logic
and never fabricates results when an agent implementation is missing.
"""
from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any, Literal, Protocol, runtime_checkable

from ai.schemas.outputs import (
    AgentInput,
    CorrelationOutput,
    IncidentAnalystOutput,
    LogAnalystOutput,
    ResponseAdvisorOutput,
    Strict,
    ThreatHunterOutput,
)

AgentName = Literal[
    "log_analyst",
    "correlation_agent",
    "threat_hunter",
    "incident_analyst",
    "response_advisor",
]

REQUIRED_AGENTS: tuple[AgentName, ...] = (
    "log_analyst",
    "correlation_agent",
    "threat_hunter",
    "incident_analyst",
    "response_advisor",
)


class AgentNotImplementedError(NotImplementedError):
    """Raised when an agent has no registered implementation."""

    def __init__(self, agent_name: str) -> None:
        self.agent_name = agent_name
        super().__init__(
            f"Agent '{agent_name}' is not implemented or not registered in AgentRegistry."
        )


class AgentContractError(ValueError):
    """Raised when an agent output violates its Pydantic contract or referential integrity."""

    def __init__(self, agent_name: str, detail: str) -> None:
        self.agent_name = agent_name
        self.detail = detail
        super().__init__(f"Agent '{agent_name}' contract violation: {detail}")


class AgentTimeoutError(TimeoutError):
    """Raised when an agent call exceeds its configured execution timeout."""

    def __init__(self, agent_name: str, timeout_seconds: float) -> None:
        self.agent_name = agent_name
        self.timeout_seconds = timeout_seconds
        super().__init__(
            f"Agent '{agent_name}' timed out after {timeout_seconds:.1f}s."
        )


@runtime_checkable
class AgentCallable(Protocol):
    """Protocol for any agent implementation (sync or async callable)."""

    def __call__(
        self, agent_input: AgentInput
    ) -> Strict | dict[str, Any] | Awaitable[Strict | dict[str, Any]]: ...


class AgentRegistry:
    """
    Dependency-injection registry mapping agent names to their implementations.

    By default, all slots are empty. Missing agents raise ``AgentNotImplementedError``
    at runtime rather than returning fake/stub findings.
    """

    def __init__(
        self,
        *,
        log_analyst: AgentCallable | None = None,
        correlation_agent: AgentCallable | None = None,
        threat_hunter: AgentCallable | None = None,
        incident_analyst: AgentCallable | None = None,
        response_advisor: AgentCallable | None = None,
    ) -> None:
        self._agents: dict[AgentName, AgentCallable] = {}
        initial: dict[AgentName, AgentCallable | None] = {
            "log_analyst": log_analyst,
            "correlation_agent": correlation_agent,
            "threat_hunter": threat_hunter,
            "incident_analyst": incident_analyst,
            "response_advisor": response_advisor,
        }
        for name, impl in initial.items():
            if impl is not None:
                self.register(name, impl)

    def register(self, name: AgentName, implementation: AgentCallable) -> None:
        """Register a sync or async callable for ``name``."""
        if name not in REQUIRED_AGENTS:
            raise ValueError(f"Unknown agent name: {name!r}")
        if not callable(implementation):
            raise TypeError(f"Implementation for {name!r} must be callable.")
        self._agents[name] = implementation

    def get(self, name: AgentName) -> AgentCallable:
        """Return the registered agent callable or raise ``AgentNotImplementedError``."""
        impl = self._agents.get(name)
        if impl is None:
            raise AgentNotImplementedError(name)
        return impl

    def has(self, name: AgentName) -> bool:
        return name in self._agents

    def missing_agents(self) -> list[AgentName]:
        return [name for name in REQUIRED_AGENTS if name not in self._agents]


def get_expected_output_type(name: AgentName) -> type[Strict]:
    """Return the authoritative Pydantic output model for an agent."""
    mapping: dict[AgentName, type[Strict]] = {
        "log_analyst": LogAnalystOutput,
        "correlation_agent": CorrelationOutput,
        "threat_hunter": ThreatHunterOutput,
        "incident_analyst": IncidentAnalystOutput,
        "response_advisor": ResponseAdvisorOutput,
    }
    return mapping[name]
