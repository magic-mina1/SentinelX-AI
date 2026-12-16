"""Translate persisted telemetry and LangGraph progress at the API boundary."""

from contextlib import asynccontextmanager
from datetime import UTC
from importlib import import_module

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.types import Command
from sqlalchemy.engine import make_url

from ai.graph import build_investigation_graph
from ai.interfaces import AgentRegistry
from ai.nodes import NodeExecutionConfig
from ai.schemas.outputs import EventContext, EvidenceItem
from ai.state import create_initial_state
from app.core.config import get_settings
from app.models.events import SecurityEvent
from app.models.investigations import Evidence, Investigation

AGENT_OUTPUTS = {
    "log_analyst": "classified_events",
    "correlation_agent": "correlated_groups",
    "threat_hunter": "attack_hypotheses",
    "incident_analyst": "incident_analysis",
    "response_advisor": "response_recommendations",
}


@asynccontextmanager
async def open_graph(registry: AgentRegistry):
    settings = get_settings()
    database = make_url(settings.database_migration_url or settings.database_url)
    if database.get_backend_name() == "sqlite":
        async with AsyncSqliteSaver.from_conn_string(settings.investigation_checkpoint_path) as saver:
            yield build_investigation_graph(
                registry, checkpointer=saver, config=NodeExecutionConfig.from_env()
            )
        return

    query = dict(database.query)
    ssl = query.pop("ssl", None)
    if ssl:
        query.setdefault("sslmode", ssl)
    connection = database.set(drivername="postgresql", query=query).render_as_string(hide_password=False)
    async with AsyncPostgresSaver.from_conn_string(connection) as saver:
        # Serialize the saver's schema bootstrap across API workers.
        await saver.conn.execute("SELECT pg_advisory_lock(718311045)")
        try:
            await saver.setup()
        finally:
            await saver.conn.execute("SELECT pg_advisory_unlock(718311045)")
        yield build_investigation_graph(registry, checkpointer=saver, config=NodeExecutionConfig.from_env())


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
            timestamp = timestamp.replace(tzinfo=UTC)
        context.append(
            EventContext(
                id=str(event.id),
                occurred_at=timestamp.astimezone(UTC).isoformat(),
                event_category=event.event_category,
                rule_id=event.rule_id,
                rule_level=event.rule_level,
                rule_description=event.rule_description,
                agent_id=event.agent_id,
                agent_name=event.agent_name,
                src_ip=event.src_ip,
                dst_ip=event.dst_ip,
                username=event.username,
            ).model_dump(mode="json")
        )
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
    config = {"configurable": {"thread_id": f"inv-{investigation.id}"}}
    async with open_graph(registry) as graph:
        async for mode, payload in graph.astream(
            initial, config, stream_mode=["tasks", "updates", "values"], durability="sync"
        ):
            yield mode, payload


async def resume_graph(registry: AgentRegistry, investigation_id, payload: dict):
    config = {"configurable": {"thread_id": f"inv-{investigation_id}"}}
    async with open_graph(registry) as graph:
        snapshot = await graph.aget_state(config)
        if snapshot.next == ("human_approval",):
            return await graph.ainvoke(Command(resume=payload), config, durability="sync")

        # The checkpoint may already be finalized if the SQL transaction failed
        # after the graph completed. Reuse it only for the same decision.
        recorded = snapshot.values.get("human_approval") or {}
        keys = ("decision", "approved_by", "approved_actions")
        if not snapshot.next and recorded and all(recorded.get(key) == payload[key] for key in keys):
            return snapshot.values
        return None
