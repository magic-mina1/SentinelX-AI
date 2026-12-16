"""Send one representative per set of identical events to the LLM, then expand the result."""

import json

from ai.schemas.outputs import AgentInput, LogAnalystOutput

_KEY_FIELDS = (
    "event_category",
    "rule_id",
    "rule_level",
    "rule_description",
    "agent_id",
    "agent_name",
    "src_ip",
    "dst_ip",
    "username",
)


def _evidence_by_event(agent_input: AgentInput) -> dict:
    found: dict = {}
    for item in agent_input.evidence:
        found.setdefault(item.event_id, []).append(item)
    return found


def group_events(agent_input: AgentInput) -> tuple[AgentInput, dict]:
    """Return (reduced input, {representative event id: all member ids})."""
    evidence = _evidence_by_event(agent_input)
    representatives: dict = {}
    groups: dict = {}
    for event in agent_input.events:
        own = evidence.get(event.id, [])
        key = json.dumps(
            [
                [getattr(event, name) for name in _KEY_FIELDS],
                sorted(
                    json.dumps([e.evidence_type, e.description, e.artifact_data], sort_keys=True, default=str)
                    for e in own
                ),
                None if own else event.id,  # never merge events that have no evidence
            ],
            default=str,
        )
        representative = representatives.setdefault(key, event.id)
        groups.setdefault(representative, []).append(event.id)

    reduced = agent_input.model_copy(
        update={
            "events": [e for e in agent_input.events if e.id in groups],
            "evidence": [e for e in agent_input.evidence if e.event_id is None or e.event_id in groups],
        }
    )
    return reduced, groups


def group_note(agent_input: AgentInput, groups: dict) -> str:
    """Platform-generated counts so the summary reflects the real volume."""
    times = {e.id: e.occurred_at for e in agent_input.events}
    lines = ["## Repeated events", "Each event below stands for several identical events:"]
    for representative, members in groups.items():
        if len(members) > 1:
            seen = sorted(times[m] for m in members)
            lines.append(f"- {representative}: {len(members)} occurrences, {seen[0]} to {seen[-1]}")
    return "\n".join(lines) if len(lines) > 2 else ""


def expand_output(output: LogAnalystOutput, agent_input: AgentInput, groups: dict) -> LogAnalystOutput:
    """Apply each representative's classification to every member, citing its own evidence."""
    evidence = _evidence_by_event(agent_input)
    classified = {c.event_id: c for c in output.event_classifications}
    expanded = []
    for representative, members in groups.items():
        result = classified.get(representative)
        if result is None:
            continue
        for member in members:
            own = [e.id for e in evidence.get(member, [])]
            expanded.append(
                result.model_copy(update={"event_id": member, "evidence_ids": own or result.evidence_ids})
            )
    order = {e.id: i for i, e in enumerate(agent_input.events)}
    expanded.sort(key=lambda c: order[c.event_id])
    return output.model_copy(update={"event_classifications": expanded})


def split_batches(reduced: AgentInput, size: int = 4) -> list[AgentInput]:
    """Split the representatives so each LLM request stays under the provider's token limit."""
    batches = []
    for start in range(0, len(reduced.events), size):
        events = reduced.events[start : start + size]
        ids = {e.id for e in events}
        evidence = [e for e in reduced.evidence if e.event_id is None or e.event_id in ids]
        batches.append(reduced.model_copy(update={"events": events, "evidence": evidence}))
    return batches or [reduced]


def _fit_summary(outputs: list[LogAnalystOutput], limit: int = 1000) -> str:
    """Join batch summaries without exceeding the schema's Text max length."""
    joined = " ".join(o.summary.strip() for o in outputs if o.summary.strip())
    if len(joined) <= limit:
        return joined
    return joined[: limit - 3].rstrip() + "..."


def merge_outputs(outputs: list[LogAnalystOutput]) -> LogAnalystOutput:
    return LogAnalystOutput(
        agent="log_analyst",
        event_classifications=[c for o in outputs for c in o.event_classifications],
        summary=_fit_summary(outputs),
        uncertainties=list(dict.fromkeys(u for o in outputs for u in o.uncertainties)),
    )
