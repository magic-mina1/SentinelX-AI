"""
Deterministic conditional routing functions for the SentinelX AI LangGraph orchestrator.

All routing functions are pure, stateless, and independently unit-testable.
"""

from __future__ import annotations

from typing import Literal

from ai.state import InvestigationState


def route_after_input_validation(
    state: InvestigationState,
) -> Literal["log_analyst", "finalize_failure"]:
    """Proceed to Log Analyst only if input validation succeeded and events exist."""
    if state.get("execution_status") == "failed":
        return "finalize_failure"
    if not state.get("normalized_events"):
        return "finalize_failure"
    return "log_analyst"


def route_after_log_analyst(
    state: InvestigationState,
) -> Literal["correlation_agent", "finalize_failure"]:
    """Proceed to Correlation only if Log Analyst produced a valid classification output."""
    if state.get("execution_status") == "failed":
        return "finalize_failure"
    if state.get("classified_events") is None:
        return "finalize_failure"
    return "correlation_agent"


def route_after_correlation(
    state: InvestigationState,
) -> Literal["threat_hunter", "needs_review", "finalize_failure"]:
    """
    Route after Correlation Engine.

    - Failure / missing output -> ``finalize_failure``
    - No correlations AND ``candidate_incident`` is False -> ``needs_review`` (safe stop)
    - Otherwise -> ``threat_hunter``
    """
    if state.get("execution_status") == "failed":
        return "finalize_failure"
    corr = state.get("correlated_groups")
    if corr is None:
        return "finalize_failure"
    if not corr.get("candidate_incident", False) and not corr.get("correlations"):
        return "needs_review"
    return "threat_hunter"


def route_after_threat_hunter(
    state: InvestigationState,
) -> Literal["incident_analyst", "finalize_failure"]:
    """Proceed to Incident Analyst only if Threat Hunter completed without failure."""
    if state.get("execution_status") == "failed":
        return "finalize_failure"
    if state.get("attack_hypotheses") is None:
        return "finalize_failure"
    return "incident_analyst"


def route_after_incident_analyst(
    state: InvestigationState,
) -> Literal["evidence_check", "finalize_failure"]:
    """Block further execution if Incident Analyst failed or returned invalid/missing output."""
    if state.get("execution_status") == "failed":
        return "finalize_failure"
    if state.get("incident_analysis") is None:
        return "finalize_failure"
    return "evidence_check"


def route_after_evidence_check(
    state: InvestigationState,
) -> Literal["response_advisor", "needs_review", "finalize_failure"]:
    """
    Route based on deterministic evidence sufficiency check.

    - Invalid/missing incident analysis -> ``finalize_failure``
    - Insufficient evidence (``needs_review=True``) -> ``needs_review``
    - Sufficient evidence -> ``response_advisor``
    """
    if state.get("execution_status") == "failed":
        return "finalize_failure"
    if state.get("needs_review", False):
        return "needs_review"
    analysis = state.get("incident_analysis") or {}
    if not analysis.get("evidence_sufficient", False):
        return "needs_review"
    return "response_advisor"


def route_after_response_advisor(
    state: InvestigationState,
) -> Literal["human_approval", "finalize_failure"]:
    """Proceed to Human Approval only if Response Advisor succeeded."""
    if state.get("execution_status") == "failed":
        return "finalize_failure"
    if state.get("response_recommendations") is None:
        return "finalize_failure"
    return "human_approval"


def route_after_human_approval(
    state: InvestigationState,
) -> Literal["publish_result", "record_rejection", "finalize_failure"]:
    """
    Enforce explicit human authorization before publishing response recommendations.

    Never routes to ``publish_result`` unless ``human_approval_status == "approved"``
    and a valid ``human_approval`` record confirms ``decision == "approved"``.
    """
    if state.get("execution_status") == "failed":
        return "finalize_failure"

    status = state.get("human_approval_status")
    record = state.get("human_approval") or {}

    if status == "approved" and record.get("decision") == "approved":
        return "publish_result"
    if status == "rejected" and record.get("decision") == "rejected":
        return "record_rejection"
    return "finalize_failure"
