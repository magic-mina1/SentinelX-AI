"""Shared Pydantic v2 contracts for the SentinelX-AI multi-agent system.

The binding file is :mod:`ai.schemas.outputs` (Agent Contracts v1.1); input
models live in :mod:`ai.schemas.inputs`. Re-exported here so the Backend and
every agent can ``from ai.schemas import AgentInput, LogAnalystOutput``.
"""

from ai.schemas.inputs import AgentInput, EventContext, EvidenceItem, PriorOutputs
from ai.schemas.outputs import (
    ActionType,
    Certainty,
    CorrelationGroup,
    CorrelationOutput,
    EventCategory,
    EventClassification,
    IncidentAnalystOutput,
    LogAnalystOutput,
    MITRE_TECHNIQUE_ID_PATTERN,
    OperationalRisk,
    Priority,
    RecommendedAction,
    Relationship,
    ResponseAdvisorOutput,
    Severity,
    Technique,
    ThreatHunterOutput,
    is_valid_mitre_technique_id,
)

__all__ = [
    "ActionType",
    "AgentInput",
    "Certainty",
    "CorrelationGroup",
    "CorrelationOutput",
    "EventCategory",
    "EventClassification",
    "EventContext",
    "EvidenceItem",
    "IncidentAnalystOutput",
    "LogAnalystOutput",
    "MITRE_TECHNIQUE_ID_PATTERN",
    "OperationalRisk",
    "PriorOutputs",
    "Priority",
    "RecommendedAction",
    "Relationship",
    "ResponseAdvisorOutput",
    "Severity",
    "Technique",
    "ThreatHunterOutput",
    "is_valid_mitre_technique_id",
]
