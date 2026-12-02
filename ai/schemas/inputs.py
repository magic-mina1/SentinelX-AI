"""Pydantic v2 input contracts shared by every SentinelX-AI agent.

The Backend builds an ``AgentInput`` bundle per agent run from real database
records: normalized ``security_events`` rows (``EventContext``), pre-built
``evidence`` rows (``EvidenceItem`` — created by the Backend Evidence Builder
before any LLM runs), and previously produced agent outputs (``PriorOutputs``).

Field naming follows the Backend exactly (Agent Contracts v1.1, rule D6):
``event_category``, ``src_ip``, ``dst_ip``, ``occurred_at``, ``rule_level``,
``artifact_data``. Every model rejects unexpected fields (``extra="forbid"``).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from ai.schemas.outputs import (
    CorrelationOutput,
    EventCategory,
    IncidentAnalystOutput,
    LogAnalystOutput,
    ThreatHunterOutput,
)


class EventContext(BaseModel):
    """One normalized security event as received by an agent (Backend naming).

    ``rule_level`` is bounded 0–15 (Wazuh levels, Agent Contracts v1.1 — the
    Backend JSON/Pydantic contracts are being aligned to the same maximum).
    ``event_category`` mirrors the closed Backend ``EventCategory`` enum.
    """

    model_config = ConfigDict(extra="forbid")

    event_id: str = Field(..., min_length=1)
    external_event_id: str | None = Field(default=None, min_length=1, max_length=255)
    source: str = Field(default="wazuh", max_length=64)
    agent_id: str | None = Field(default=None, max_length=64)
    agent_name: str | None = Field(default=None, max_length=255)
    rule_id: str = Field(..., min_length=1, max_length=64)
    rule_level: int = Field(..., ge=0, le=15)
    rule_description: str = Field(..., min_length=1)
    event_category: EventCategory
    src_ip: str | None = Field(default=None, max_length=64)
    dst_ip: str | None = Field(default=None, max_length=64)
    username: str | None = Field(default=None, max_length=255)
    occurred_at: datetime
    ingested_at: datetime | None = None
    raw_payload: dict[str, Any] = Field(default_factory=dict)
    normalized_payload: dict[str, Any] = Field(default_factory=dict)
    full_log: str | None = None
    artifact_data: dict[str, Any] = Field(default_factory=dict)


class EvidenceItem(BaseModel):
    """One evidence record pre-built by the Backend Evidence Builder.

    Agents may cite ``evidence_id`` values only — never invent them. Matches
    the ``evidence`` table (``event_id``, ``evidence_type``, ``description``,
    ``artifact_data``, ``integrity_hash``) with the DB ``id`` mapped to
    ``evidence_id``.
    """

    model_config = ConfigDict(extra="forbid")

    evidence_id: str = Field(..., min_length=1)
    event_id: str | None = Field(default=None, min_length=1)
    evidence_type: str = Field(..., min_length=1, max_length=64)
    description: str = Field(..., min_length=1)
    artifact_data: dict[str, Any] = Field(default_factory=dict)
    integrity_hash: str | None = Field(default=None, min_length=1, max_length=128)


class PriorOutputs(BaseModel):
    """Outputs produced by earlier agents in the pipeline, if available.

    Which fields are populated depends on the agent's position in the
    delivery chain (Agent Contracts v1.1, section 1):

    * Log Analyst receives ``correlation_agent``.
    * Threat Hunter receives ``correlation_agent`` + ``log_analyst``.
    * Incident Analyst receives ``log_analyst`` + ``threat_hunter``.
    * Response Advisor receives ``incident_analyst`` (+ ``threat_hunter``).
    """

    model_config = ConfigDict(extra="forbid")

    correlation_agent: CorrelationOutput | None = None
    log_analyst: LogAnalystOutput | None = None
    threat_hunter: ThreatHunterOutput | None = None
    incident_analyst: IncidentAnalystOutput | None = None


class AgentInput(BaseModel):
    """The input bundle the Backend builds for a single agent invocation."""

    model_config = ConfigDict(extra="forbid")

    investigation_id: str = Field(..., min_length=1)
    incident_id: str = Field(..., min_length=1)
    events: list[EventContext] = Field(default_factory=list)
    evidence: list[EvidenceItem] = Field(default_factory=list)
    prior_outputs: PriorOutputs = Field(default_factory=PriorOutputs)


__all__ = [
    "AgentInput",
    "EventContext",
    "EvidenceItem",
    "PriorOutputs",
]
