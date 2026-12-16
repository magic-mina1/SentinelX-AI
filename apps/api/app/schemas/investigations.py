"""Pydantic v2 schemas for investigations, evidence, timeline, approvals, automation, and dashboard."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class InvestigateRequest(BaseModel):
    force_rerun: bool = False


class InvestigateTriggerResponse(BaseModel):
    investigation_id: UUID
    status: str
    stream_url: str
    deterministic_fallback: bool = False
    message: str | None = None


class CloseIncidentRequest(BaseModel):
    resolution_note: str = Field(..., min_length=3, max_length=2000)


class ContainIncidentRequest(BaseModel):
    containment_note: str | None = Field(default=None, max_length=2000)


class AgentRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    agent_name: str
    step_order: int
    status: str
    input_summary: dict[str, Any]
    output_payload: dict[str, Any]
    error_message: str | None
    duration_ms: int | None
    started_at: datetime
    completed_at: datetime | None


class EvidenceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    investigation_id: UUID
    event_id: UUID | None
    evidence_type: str
    description: str
    artifact_data: dict[str, Any]
    integrity_hash: str | None
    created_at: datetime


class AttackTechniqueOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tactic: str
    technique_id: str
    technique_name: str
    confidence: float
    evidence_ids: list[str]
    rationale: str
    created_at: datetime


class ResponseActionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    incident_id: UUID
    investigation_id: UUID
    action_type: str
    priority: str
    description: str
    operational_risk: str
    approval_status: str
    approved_by: UUID | None
    approval_comment: str | None
    approved_at: datetime | None
    created_at: datetime


class ResponseActionApproveRequest(BaseModel):
    comment: str | None = Field(default=None, max_length=2000)


class PaginatedResponseActionsResponse(BaseModel):
    items: list[ResponseActionOut]
    total: int
    page: int
    limit: int


class AutomationStatusOut(BaseModel):
    configured: bool
    recent_runs_total: int = 0
    recent_runs_failed: int = 0
    recent_runs_succeeded: int = 0
    state: str = "not_configured"
    reason: str


class AgentStatusOut(BaseModel):
    agent_name: str
    last_status: str | None = None
    last_run_at: datetime | None = None
    duration_ms: int | None = None
    run_count: int = 0


class InvestigationDetailResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    incident_id: UUID
    status: str
    trigger_type: str
    executive_summary: str | None
    limitations: list[str]
    evidence_sufficient: bool
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    agent_runs: list[AgentRunOut] = Field(default_factory=list)
    evidence: list[EvidenceOut] = Field(default_factory=list)
    attack_techniques: list[AttackTechniqueOut] = Field(default_factory=list)
    response_actions: list[ResponseActionOut] = Field(default_factory=list)


class TimelineEntry(BaseModel):
    timestamp: datetime
    entry_type: Literal["event", "agent_run", "approval", "automation"]
    title: str
    details: dict[str, Any] = Field(default_factory=dict)


class IncidentTimelineResponse(BaseModel):
    incident_id: UUID
    items: list[TimelineEntry]
    attack_techniques: list[AttackTechniqueOut] = Field(default_factory=list)


class IncidentEvidenceResponse(BaseModel):
    incident_id: UUID
    items: list[EvidenceOut]


class ApprovalRequest(BaseModel):
    action_id: UUID
    decision: Literal["approved", "rejected"]
    comment: str = Field(..., min_length=1, max_length=2000)


class AutomationTriggerRequest(BaseModel):
    incident_id: UUID
    workflow_name: Literal["workflow_a_triage", "workflow_b_approval", "workflow_c_lifecycle"]
    response_action_id: UUID | None = None
    idempotency_key: str = Field(..., min_length=1, max_length=255)


class AutomationTriggerResponse(BaseModel):
    automation_run_id: UUID
    status: str


class AutomationCallbackRequest(BaseModel):
    idempotency_key: str = Field(..., min_length=1, max_length=255)
    incident_id: UUID
    workflow_name: Literal["workflow_a_triage", "workflow_b_approval", "workflow_c_lifecycle"]
    status: Literal["running", "succeeded", "failed"]
    external_reference: str | None = Field(default=None, max_length=255)
    response_payload: dict[str, Any] = Field(default_factory=dict)
    error_message: str | None = Field(default=None, max_length=2000)


class AutomationCallbackResponse(BaseModel):
    automation_run_id: UUID
    incident_id: UUID
    workflow_name: str
    idempotency_key: str
    status: str
    external_reference: str | None = None


class AutomationRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    incident_id: UUID
    response_action_id: UUID | None
    workflow_name: str
    idempotency_key: str
    status: str
    external_reference: str | None
    request_payload: dict[str, Any]
    response_payload: dict[str, Any]
    triggered_at: datetime
    completed_at: datetime | None
    error_message: str | None = None
    response_status: int | None = None


class PaginatedAutomationRunsResponse(BaseModel):
    items: list[AutomationRunOut]
    total: int
    page: int
    limit: int


class MitreTacticCount(BaseModel):
    tactic: str
    count: int


class DashboardSummaryResponse(BaseModel):
    open_incidents: int
    critical_count: int
    events_24h: int
    pending_approvals: int
    mitre_top_tactics: list[MitreTacticCount]
    severity_distribution: dict[str, int]
