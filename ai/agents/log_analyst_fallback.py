"""Deterministic Log Analyst fallback used when no LLM is configured.

Classifies only from the event_category the backend already assigned.
It never invents a classification or an evidence id, and it labels itself
as non-AI in every reason and in the summary.
"""

from __future__ import annotations

from ai.schemas.outputs import (
    AgentInput,
    EventCategory,
    EventClassification,
    LogAnalystOutput,
)

FALLBACK_LABEL = "Deterministic fallback (no LLM configured)"
FALLBACK_CONFIDENCE = 0.5


def log_analyst_fallback(agent_input: AgentInput) -> LogAnalystOutput:
    evidence_by_event: dict[str, list[str]] = {}
    for item in agent_input.evidence:
        if item.event_id:
            evidence_by_event.setdefault(item.event_id, []).append(item.id)

    classifications: list[EventClassification] = []
    uncertainties: list[str] = []

    for event in agent_input.events:
        ids = evidence_by_event.get(event.id)
        if not ids:
            uncertainties.append(f"Event {event.id} has no linked evidence and was not classified.")
            continue
        category = event.event_category or EventCategory.other
        if event.event_category is None:
            uncertainties.append(f"Event {event.id} has no category from the backend; labeled 'other'.")
        classifications.append(
            EventClassification(
                event_id=event.id,
                classification=category,
                reason=f"{FALLBACK_LABEL}: category '{category.value}' taken from backend event data.",
                evidence_ids=list(ids),
                confidence=FALLBACK_CONFIDENCE,
            )
        )

    summary = (
        f"{FALLBACK_LABEL}: {len(classifications)} of {len(agent_input.events)} "
        "event(s) classified from backend-provided categories. This is not AI analysis."
    )
    return LogAnalystOutput(
        agent="log_analyst",
        event_classifications=classifications,
        summary=summary,
        uncertainties=uncertainties,
    )
