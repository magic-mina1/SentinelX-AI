"""
Shared LangGraph Investigation State for SentinelX AI.

Design rules:
  1. Never store secrets, API keys, or credentials in state.
  2. ``original_events`` is immutable input telemetry; nodes must never mutate or overwrite it.
  3. All evidence references must trace back to ``evidence_references`` and ``normalized_events`` IDs.
  4. Nodes return partial state dicts containing only the fields they own.

Field Ownership Matrix (Read / Write):
  - ``investigation_id``, ``incident_id``:
      Written by: orchestrator initialization
      Read by: all nodes, routing, persistence hooks
  - ``original_events``:
      Written by: orchestrator initialization (immutable thereafter)
      Read by: input validator, audit/final result
  - ``normalized_events``, ``evidence_references``:
      Written by: orchestrator initialization / validate_input
      Read by: all agent nodes, reference validator
  - ``classified_events``:
      Written by: log_analyst_node
      Read by: correlation_node, threat_hunter_node, incident_analyst_node, response_advisor_node, finalizer
  - ``correlated_groups``:
      Written by: correlation_node
      Read by: routing, threat_hunter_node, incident_analyst_node, response_advisor_node, finalizer
  - ``attack_hypotheses``:
      Written by: threat_hunter_node
      Read by: incident_analyst_node, response_advisor_node, finalizer
  - ``incident_analysis``:
      Written by: incident_analyst_node
      Read by: routing, evidence_sufficiency_node, response_advisor_node, finalizer
  - ``response_recommendations``:
      Written by: response_advisor_node
      Read by: human_approval_node, publish_result_node, record_rejection_node
  - ``investigation_timeline``:
      Appended by: every lifecycle node (via ``append_timeline`` helper)
      Read by: incident_analyst_node, finalizer
  - ``current_stage``, ``execution_status``:
      Written by: active node / terminal nodes
      Read by: routing, orchestrator, SSE/status consumers
  - ``errors``, ``warnings``:
      Appended by: any node encountering an error/warning
      Read by: routing, finalizer
  - ``needs_review``, ``review_reasons``:
      Written by: evidence_sufficiency_node, needs_review_node, correlation_routing
      Read by: routing, finalizer
  - ``human_approval_status``, ``human_approval``:
      Written by: human_approval_node (from explicit human decision only)
      Read by: routing, publish_result_node, record_rejection_node
  - ``final_result``:
      Written by: publish_result_node, record_rejection_node, needs_review_node, finalize_failure_node
      Read by: orchestrator caller / Backend API
"""

from __future__ import annotations

from copy import deepcopy
from datetime import UTC, datetime
from typing import Any, Literal, TypedDict

from pydantic import BaseModel, ConfigDict, Field, model_validator

ExecutionStatus = Literal[
    "queued",
    "running",
    "waiting_approval",
    "needs_review",
    "completed",
    "partial",
    "failed",
    "rejected",
]

HumanApprovalStatus = Literal[
    "not_required",
    "pending",
    "approved",
    "rejected",
]

InvestigationStage = Literal[
    "init",
    "validate_input",
    "log_analyst",
    "correlation_agent",
    "threat_hunter",
    "incident_analyst",
    "evidence_check",
    "needs_review",
    "response_advisor",
    "human_approval",
    "publish_result",
    "record_rejection",
    "finalize_failure",
]


def utcnow_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(UTC).isoformat()


class ExecutionError(BaseModel):
    """Structured error record preserved in state on node/validation/dependency failures."""

    model_config = ConfigDict(extra="forbid")

    stage: str
    error_type: str
    message: str
    attempt: int = 1
    recoverable: bool = False
    timestamp: str = Field(default_factory=utcnow_iso)


class ExecutionWarning(BaseModel):
    """Non-fatal warning recorded during orchestration."""

    model_config = ConfigDict(extra="forbid")

    stage: str
    code: str
    message: str
    timestamp: str = Field(default_factory=utcnow_iso)


class TimelineEntry(BaseModel):
    """Audit timeline entry for investigation execution."""

    model_config = ConfigDict(extra="forbid")

    stage: str
    status: Literal["started", "completed", "skipped", "failed", "paused", "resumed"]
    message: str
    timestamp: str = Field(default_factory=utcnow_iso)
    metadata: dict[str, Any] = Field(default_factory=dict)


class HumanApprovalRecord(BaseModel):
    """Explicit human authorization decision for proposed response actions."""

    model_config = ConfigDict(extra="forbid")

    decision: Literal["approved", "rejected"]
    approved_by: str | None = None
    approved_at: str = Field(default_factory=utcnow_iso)
    approved_actions: list[str] = Field(default_factory=list)
    rejection_reason: str | None = None
    notes: str | None = None

    @model_validator(mode="after")
    def _validate_approver_identity(self) -> HumanApprovalRecord:
        if self.approved_by is not None:
            stripped = self.approved_by.strip()
            self.approved_by = stripped or None
        if self.decision == "approved" and not self.approved_by:
            raise ValueError("approved_by must be a non-empty identity when decision is 'approved'.")
        return self


class FinalInvestigationResult(BaseModel):
    """Terminal output bundle produced by the orchestrator."""

    model_config = ConfigDict(extra="forbid")

    investigation_id: str
    incident_id: str
    execution_status: ExecutionStatus
    human_approval_status: HumanApprovalStatus
    needs_review: bool = False
    review_reasons: list[str] = Field(default_factory=list)
    classified_events: dict[str, Any] | None = None
    correlated_groups: dict[str, Any] | None = None
    attack_hypotheses: dict[str, Any] | None = None
    incident_analysis: dict[str, Any] | None = None
    response_recommendations: dict[str, Any] | None = None
    human_approval: dict[str, Any] | None = None
    actions_executed: list[str] = Field(
        default_factory=list
    )  # Always empty; orchestrator never auto-executes
    errors: list[dict[str, Any]] = Field(default_factory=list)
    warnings: list[dict[str, Any]] = Field(default_factory=list)
    completed_at: str = Field(default_factory=utcnow_iso)


class InvestigationState(TypedDict):
    """Typed shared state passed between LangGraph nodes."""

    investigation_id: str
    incident_id: str
    original_events: list[dict[str, Any]]
    normalized_events: list[dict[str, Any]]
    evidence_references: list[dict[str, Any]]
    classified_events: dict[str, Any] | None
    correlated_groups: dict[str, Any] | None
    attack_hypotheses: dict[str, Any] | None
    incident_analysis: dict[str, Any] | None
    response_recommendations: dict[str, Any] | None
    investigation_timeline: list[dict[str, Any]]
    current_stage: InvestigationStage
    execution_status: ExecutionStatus
    errors: list[dict[str, Any]]
    warnings: list[dict[str, Any]]
    needs_review: bool
    review_reasons: list[str]
    human_approval_status: HumanApprovalStatus
    human_approval: dict[str, Any] | None
    final_result: dict[str, Any] | None


def create_initial_state(
    *,
    investigation_id: str,
    incident_id: str,
    original_events: list[dict[str, Any]],
    normalized_events: list[dict[str, Any]] | None = None,
    evidence_references: list[dict[str, Any]] | None = None,
) -> InvestigationState:
    """
    Create a clean initial ``InvestigationState`` with defensive deep copies.

    ``original_events`` is deep-copied so downstream normalization or agent steps
    cannot mutate caller-owned raw event payloads.
    """
    raw_copy = deepcopy(original_events)
    norm_copy = deepcopy(normalized_events) if normalized_events is not None else deepcopy(original_events)
    ev_copy = deepcopy(evidence_references) if evidence_references is not None else []

    return InvestigationState(
        investigation_id=investigation_id,
        incident_id=incident_id,
        original_events=raw_copy,
        normalized_events=norm_copy,
        evidence_references=ev_copy,
        classified_events=None,
        correlated_groups=None,
        attack_hypotheses=None,
        incident_analysis=None,
        response_recommendations=None,
        investigation_timeline=[
            TimelineEntry(
                stage="init",
                status="completed",
                message="Investigation state initialized.",
                metadata={"event_count": len(raw_copy), "evidence_count": len(ev_copy)},
            ).model_dump(mode="json")
        ],
        current_stage="init",
        execution_status="queued",
        errors=[],
        warnings=[],
        needs_review=False,
        review_reasons=[],
        human_approval_status="not_required",
        human_approval=None,
        final_result=None,
    )


def append_timeline(
    state: InvestigationState,
    *,
    stage: str,
    status: Literal["started", "completed", "skipped", "failed", "paused", "resumed"],
    message: str,
    metadata: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Return a new timeline list with the entry appended (non-mutating)."""
    entry = TimelineEntry(
        stage=stage,
        status=status,
        message=message,
        metadata=metadata or {},
    ).model_dump(mode="json")
    return [*state.get("investigation_timeline", []), entry]


def append_error(
    state: InvestigationState,
    *,
    stage: str,
    error_type: str,
    message: str,
    attempt: int = 1,
    recoverable: bool = False,
) -> list[dict[str, Any]]:
    """Return a new errors list with the structured error appended (non-mutating)."""
    err = ExecutionError(
        stage=stage,
        error_type=error_type,
        message=message,
        attempt=attempt,
        recoverable=recoverable,
    ).model_dump(mode="json")
    return [*state.get("errors", []), err]


def append_warning(
    state: InvestigationState,
    *,
    stage: str,
    code: str,
    message: str,
) -> list[dict[str, Any]]:
    """Return a new warnings list with the structured warning appended (non-mutating)."""
    warn = ExecutionWarning(
        stage=stage,
        code=code,
        message=message,
    ).model_dump(mode="json")
    return [*state.get("warnings", []), warn]
