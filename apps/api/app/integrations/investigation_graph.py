"""Translate persisted telemetry and LangGraph progress at the API boundary."""

from datetime import datetime, timezone
from importlib import import_module

from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from ai.graph import build_investigation_graph
from ai.interfaces import AgentRegistry
from ai.nodes import NodeExecutionConfig
from ai.schemas.outputs import EventContext, EvidenceItem
from ai.state import create_initial_state

from app.models.events import SecurityEvent
from app.models.investigations import Evidence, Investigation


AGENT_OUTPUTS = {
    "log_analyst": "classified_events",
    "correlation_agent": "correlated_groups",
    "threat_hunter": "attack_hypotheses",
    "incident_analyst": "incident_analysis",
    "response_advisor": "response_recommendations",
}

_CHECKPOINTER = MemorySaver()  # same instance for run and resume


def load_registry(factory_path: str) -> AgentRegistry:
    module_name, separator, factory_name = factory_path.partition(":")
    if not separator or not module_name or not factory_name:
        raise ValueError("INVESTIGATION_AGENT_REGISTRY must have the form module:factory")
    registry = getattr(import_module(module_name), factory_name)()
    if not isinstance(registry, AgentRegistry):
        raise TypeError("The configured factory must return an AgentRegistry")
    return registry


async def stream_graph(
    registry: AgentRegistry,
    investigation: Investigation,
    events: list[SecurityEvent],
    evidence: list[Evidence],
):
    context = []
    for event in events:
        timestamp = event.occurred_at
        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=timezone.utc)
        context.append(EventContext(
            id=str(event.id),
            occurred_at=timestamp.astimezone(timezone.utc).isoformat(),
            event_category=event.event_category,
            rule_id=event.rule_id,
            rule_level=event.rule_level,
            rule_description=event.rule_description,
            agent_id=event.agent_id,
            agent_name=event.agent_name,
            src_ip=event.src_ip,
            dst_ip=event.dst_ip,
            username=event.username,
        ).model_dump(mode="json"))
    references = [
        EvidenceItem(
            id=str(item.id),
            event_id=str(item.event_id) if item.event_id else None,
            evidence_type=item.evidence_type,
            description=item.description,
            artifact_data=item.artifact_data,
        ).model_dump(mode="json")
        for item in evidence
    ]
    initial = create_initial_state(
        investigation_id=str(investigation.id),
        incident_id=str(investigation.incident_id),
        original_events=context,
        evidence_references=references,
    )
    graph = build_investigation_graph(
        registry, checkpointer=_CHECKPOINTER, config=NodeExecutionConfig.from_env()
    )
    config = {"configurable": {"thread_id": f"inv-{investigation.id}"}}
    async for mode, payload in graph.astream(initial, config, stream_mode=["tasks", "updates", "values"]):
        yield mode, payload


async def resume_graph(registry, investigation_id, decision, approved_by, reason=None):
    graph = build_investigation_graph(
        registry, checkpointer=_CHECKPOINTER, config=NodeExecutionConfig.from_env()
    )
    config = {"configurable": {"thread_id": f"inv-{investigation_id}"}}
    snapshot = await graph.aget_state(config)
    if not snapshot or not snapshot.next:
        return None  # no run is waiting for a decision
    payload = {
        "decision": decision,
        "approved_by": approved_by,
        "approved_at": datetime.now(timezone.utc).isoformat(),
        "rejection_reason": reason,
    }
    return await graph.ainvoke(Command(resume=payload), config)