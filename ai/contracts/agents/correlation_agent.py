run_correlation_agent(agent_input: AgentInput) -> CorrelationOutput
"""
SentinelX AI - Deterministic Correlation Engine.

Correlates security events using shared identifiers and
chronological network relationships.

No LLM calls. No fabricated event or evidence IDs.
"""

from datetime import datetime, timezone
from itertools import combinations
from math import ceil

from ai.schemas.outputs import (
    AgentInput,
    Correlation,
    CorrelationOutput,
    Relationship,
)

MAX_WINDOW_MINUTES = 1440

def _parse_timestamp(value: str) -> datetime:
    """Parse an ISO-8601 timestamp and normalize it to UTC."""
    timestamp = datetime.fromisoformat(value.replace("Z", "+00:00"))

    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=timezone.utc)

    return timestamp.astimezone(timezone.utc)

def _agent_identity(event) -> str | None:
    """Return a usable agent identity."""
    return event.agent_id or event.agent_name

def _find_relationship(first, second):
    """Determine the strongest deterministic relationship."""

    if (
        first.src_ip
        and second.src_ip
        and first.src_ip == second.src_ip
        and first.username
        and second.username
        and first.username == second.username
    ):
        return (
            Relationship.same_source_and_username,
            0.95,
            "Events share the same source IP and username.",
        )

    if (
        first.src_ip
        and second.src_ip
        and first.src_ip == second.src_ip
    ):
        return (
            Relationship.same_source_ip,
            0.90,
            "Events share the same source IP.",
        )

    if (
        first.username
        and second.username
        and first.username == second.username
    ):
        return (
            Relationship.same_username,
            0.88,
            "Events share the same username.",
        )

    first_agent = _agent_identity(first)
    second_agent = _agent_identity(second)

    if first_agent and first_agent == second_agent:
        return (
            Relationship.same_agent,
            0.85,
            "Events originate from the same monitoring agent.",
        )

    # Detect a chronological network connection chain.
    if (
        first.dst_ip
        and second.src_ip
        and first.dst_ip == second.src_ip
    ):
        return (
            Relationship.ordered_sequence,
            0.80,
            "The destination of the earlier event matches "
            "the source of the later event.",
        )

    return None

def correlate_events(agent_input: AgentInput) -> CorrelationOutput:
    """
    Correlate event pairs deterministically.

    Rules:
    - Events must be within a maximum 24-hour window.
    - Events must have a supported relationship.
    - Every event ID comes directly from AgentInput.
    - No evidence IDs are fabricated.
    """

    events = sorted(
        agent_input.events,
        key=lambda event: _parse_timestamp(event.occurred_at),
    )

    correlations = []

    for first, second in combinations(events, 2):

        first_time = _parse_timestamp(first.occurred_at)
        second_time = _parse_timestamp(second.occurred_at)

        difference_seconds = abs(
            (second_time - first_time).total_seconds()
        )

        if difference_seconds > MAX_WINDOW_MINUTES * 60:
            continue

        window_minutes = max(
            1,
            ceil(difference_seconds / 60),
        )

        relationship_result = _find_relationship(first, second)

        if relationship_result is None:
            continue

        relationship, confidence, reason = relationship_result

        correlations.append(
            Correlation(
                event_ids=[first.id, second.id],
                relationship=relationship,
                time_window_minutes=window_minutes,
                reason=reason,
                confidence=confidence,
            )
        )

    return CorrelationOutput(
        agent="correlation_agent",
        correlations=correlations,
        candidate_incident=bool(correlations),
    )

def correlation_agent(agent_input: AgentInput) -> CorrelationOutput:
    """Callable entry point used by AgentRegistry."""
    return correlate_events(agent_input)
