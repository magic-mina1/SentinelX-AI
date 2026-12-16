"""
LangGraph StateGraph definition for SentinelX AI investigation orchestration.
"""

from __future__ import annotations

from typing import Any

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from ai.interfaces import AgentRegistry
from ai.nodes import NodeExecutionConfig, create_nodes
from ai.routing import (
    route_after_correlation,
    route_after_evidence_check,
    route_after_human_approval,
    route_after_incident_analyst,
    route_after_input_validation,
    route_after_log_analyst,
    route_after_response_advisor,
    route_after_threat_hunter,
)
from ai.state import InvestigationState


def build_investigation_graph(
    registry: AgentRegistry,
    *,
    checkpointer: BaseCheckpointSaver[Any] | None = None,
    config: NodeExecutionConfig | None = None,
):
    """
    Build and compile the SentinelX AI LangGraph investigation workflow.

    Args:
        registry: Injected agent implementations (dependency injection).
        checkpointer: LangGraph checkpointer for HITL interrupt/resume.
            Defaults to ``MemorySaver()`` for local development and testing.
        config: Node timeout/retry configuration.
    """
    nodes = create_nodes(registry, config=config)
    builder = StateGraph(InvestigationState)

    for node_name, node_fn in nodes.items():
        builder.add_node(node_name, node_fn)

    builder.add_edge(START, "validate_input")
    builder.add_conditional_edges(
        "validate_input",
        route_after_input_validation,
        {
            "log_analyst": "log_analyst",
            "finalize_failure": "finalize_failure",
        },
    )
    builder.add_conditional_edges(
        "log_analyst",
        route_after_log_analyst,
        {
            "correlation_agent": "correlation_agent",
            "finalize_failure": "finalize_failure",
        },
    )
    builder.add_conditional_edges(
        "correlation_agent",
        route_after_correlation,
        {
            "threat_hunter": "threat_hunter",
            "needs_review": "needs_review",
            "finalize_failure": "finalize_failure",
        },
    )
    builder.add_conditional_edges(
        "threat_hunter",
        route_after_threat_hunter,
        {
            "incident_analyst": "incident_analyst",
            "finalize_failure": "finalize_failure",
        },
    )
    builder.add_conditional_edges(
        "incident_analyst",
        route_after_incident_analyst,
        {
            "evidence_check": "evidence_check",
            "finalize_failure": "finalize_failure",
        },
    )
    builder.add_conditional_edges(
        "evidence_check",
        route_after_evidence_check,
        {
            "response_advisor": "response_advisor",
            "needs_review": "needs_review",
            "finalize_failure": "finalize_failure",
        },
    )
    builder.add_conditional_edges(
        "response_advisor",
        route_after_response_advisor,
        {
            "human_approval": "human_approval",
            "finalize_failure": "finalize_failure",
        },
    )
    builder.add_conditional_edges(
        "human_approval",
        route_after_human_approval,
        {
            "publish_result": "publish_result",
            "record_rejection": "record_rejection",
            "finalize_failure": "finalize_failure",
        },
    )

    builder.add_edge("needs_review", END)
    builder.add_edge("publish_result", END)
    builder.add_edge("record_rejection", END)
    builder.add_edge("finalize_failure", END)

    effective_checkpointer = checkpointer if checkpointer is not None else MemorySaver()
    return builder.compile(checkpointer=effective_checkpointer)
