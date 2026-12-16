"""
Orchestrator unit & integration tests (LangGraph + HITL + routing + error handling).

Uses injected test mocks from ``ai/mocks.py``; never tests teammate business logic.
"""

from __future__ import annotations

import time
from copy import deepcopy

import pytest
from langgraph.types import Command

from ai.interfaces import AgentRegistry
from ai.mocks import (
    build_mock_registry,
    make_mock_incident_analyst,
    mock_correlation_agent,
    mock_log_analyst,
    mock_response_advisor,
    mock_threat_hunter,
)
from ai.nodes import NodeExecutionConfig, create_nodes
from ai.orchestrator import DuplicateInvestigationError, InvestigationOrchestrator
from ai.routing import (
    route_after_correlation,
    route_after_evidence_check,
    route_after_human_approval,
    route_after_incident_analyst,
)


def _sample_events() -> list[dict]:
    return [
        {
            "id": "e1",
            "occurred_at": "2026-12-01T09:15:22Z",
            "event_category": "authentication_failure",
            "rule_id": "5710",
            "rule_level": 10,
            "rule_description": "SSH authentication failed",
            "src_ip": "192.0.2.25",
            "dst_ip": "192.0.2.10",
            "username": "admin",
        },
        {
            "id": "e2",
            "occurred_at": "2026-12-01T09:16:05Z",
            "event_category": "authentication_failure",
            "rule_id": "5710",
            "rule_level": 10,
            "rule_description": "SSH authentication failed",
            "src_ip": "192.0.2.25",
            "dst_ip": "192.0.2.10",
            "username": "admin",
        },
    ]


def _sample_evidence() -> list[dict]:
    return [
        {
            "id": "ev1",
            "event_id": "e1",
            "evidence_type": "failed_login_burst",
            "description": "Repeated failed SSH logins from 192.0.2.25",
            "artifact_data": {"count": 2},
        }
    ]


# 1. Valid investigation completes using injected mock agents (with HITL approval)
# 7. Sufficient evidence reaches Response Advisor
# 9. Approval pauses execution
# 10. Approved investigation resumes correctly
# 12. No response action is executed automatically
# 13. Original events remain unchanged
def test_valid_investigation_pauses_and_completes_on_approval():
    events = _sample_events()
    original_snapshot = deepcopy(events)
    evidence = _sample_evidence()

    orch = InvestigationOrchestrator(
        registry=build_mock_registry(evidence_sufficient=True),
        config=NodeExecutionConfig(timeout_seconds=5.0, max_retries=0),
    )

    paused = orch.start_investigation(
        investigation_id="inv-1",
        incident_id="inc-1",
        events=events,
        evidence=evidence,
    )

    # Pauses at human_approval after Response Advisor ran
    assert paused.interrupted is True
    assert paused.status == "waiting_approval"
    assert paused.state["response_recommendations"] is not None
    assert paused.state["human_approval_status"] == "pending"
    assert paused.final_result is None
    assert paused.interrupt_payload["type"] == "human_approval_required"

    # Resume with explicit human approval
    completed = orch.resume_approval(
        thread_id=paused.thread_id,
        decision="approved",
        approved_by="analyst@sentinelx.local",
        approved_actions=["investigate_account"],
        notes="Verified with SOC lead.",
    )

    assert completed.interrupted is False
    assert completed.status == "completed"
    assert completed.final_result is not None
    assert completed.final_result["execution_status"] == "completed"
    assert completed.final_result["human_approval_status"] == "approved"
    assert completed.final_result["human_approval"]["approved_by"] == "analyst@sentinelx.local"
    assert completed.final_result["actions_executed"] == []
    assert completed.state["original_events"] == original_snapshot
    assert events == original_snapshot


# 2. Empty input is handled safely
def test_empty_input_handled_safely():
    orch = InvestigationOrchestrator(
        registry=build_mock_registry(),
        config=NodeExecutionConfig(timeout_seconds=5.0, max_retries=0),
    )
    res = orch.start_investigation(
        investigation_id="inv-empty",
        incident_id="inc-empty",
        events=[],
        evidence=[],
    )
    assert res.interrupted is False
    assert res.status == "failed"
    assert res.final_result is not None
    assert res.final_result["execution_status"] == "failed"
    assert any(e["error_type"] == "EmptyInputError" for e in res.final_result["errors"])


# 3. Invalid input is rejected
def test_invalid_input_rejected():
    orch = InvestigationOrchestrator(
        registry=build_mock_registry(),
        config=NodeExecutionConfig(timeout_seconds=5.0, max_retries=0),
    )
    bad_events = [{"id": "e1", "timestamp": "bad-field-name"}]  # missing required EventContext fields
    res = orch.start_investigation(
        investigation_id="inv-invalid",
        incident_id="inc-invalid",
        events=bad_events,
        evidence=_sample_evidence(),
    )
    assert res.interrupted is False
    assert res.status == "failed"
    assert res.final_result is not None
    assert any(e["error_type"] == "InputValidationError" for e in res.final_result["errors"])
    # Original input preserved even on failure
    assert res.state["original_events"] == bad_events


# 4. Log Analyst failure stops or safely routes execution
# 14. Errors are preserved in the final state
def test_log_analyst_failure_stops_safely_and_preserves_error():
    def failing_log_analyst(_agent_input):
        raise RuntimeError("LLM provider unavailable")

    reg = AgentRegistry(
        log_analyst=failing_log_analyst,
        correlation_agent=mock_correlation_agent,
        threat_hunter=mock_threat_hunter,
        incident_analyst=make_mock_incident_analyst(),
        response_advisor=mock_response_advisor,
    )
    orch = InvestigationOrchestrator(
        registry=reg,
        config=NodeExecutionConfig(timeout_seconds=5.0, max_retries=1, retry_backoff_seconds=0.0),
    )
    res = orch.start_investigation(
        investigation_id="inv-la-fail",
        incident_id="inc-la-fail",
        events=_sample_events(),
        evidence=_sample_evidence(),
    )
    assert res.status == "failed"
    assert res.state["correlated_groups"] is None
    assert res.state["response_recommendations"] is None
    assert res.final_result is not None
    assert len(res.final_result["errors"]) == 1
    assert res.final_result["errors"][0]["stage"] == "log_analyst"
    assert res.final_result["errors"][0]["attempt"] == 2


# 5. Correlation failure is handled
def test_correlation_failure_handled():
    def failing_correlation(_agent_input):
        raise ValueError("Correlation rule engine error")

    reg = AgentRegistry(
        log_analyst=mock_log_analyst,
        correlation_agent=failing_correlation,
        threat_hunter=mock_threat_hunter,
        incident_analyst=make_mock_incident_analyst(),
        response_advisor=mock_response_advisor,
    )
    orch = InvestigationOrchestrator(
        registry=reg,
        config=NodeExecutionConfig(timeout_seconds=5.0, max_retries=0),
    )
    res = orch.start_investigation(
        investigation_id="inv-corr-fail",
        incident_id="inc-corr-fail",
        events=_sample_events(),
        evidence=_sample_evidence(),
    )
    assert res.status == "failed"
    assert res.state["classified_events"] is not None
    assert res.state["correlated_groups"] is None
    assert res.state["attack_hypotheses"] is None
    assert res.final_result is not None
    assert res.final_result["errors"][0]["stage"] == "correlation_agent"


# 6. Insufficient evidence routes to Needs Review
def test_insufficient_evidence_routes_to_needs_review():
    orch = InvestigationOrchestrator(
        registry=build_mock_registry(evidence_sufficient=False),
        config=NodeExecutionConfig(timeout_seconds=5.0, max_retries=0),
    )
    res = orch.start_investigation(
        investigation_id="inv-needs-review",
        incident_id="inc-needs-review",
        events=_sample_events(),
        evidence=_sample_evidence(),
    )
    assert res.interrupted is False
    assert res.status == "needs_review"
    assert res.state["response_recommendations"] is None
    assert res.final_result is not None
    assert res.final_result["needs_review"] is True
    assert res.final_result["execution_status"] == "needs_review"
    assert res.final_result["actions_executed"] == []


# 8. Invalid Incident Analyst output blocks further execution
def test_invalid_incident_analyst_output_blocks_response_advisor():
    advisor_called = False

    def bad_incident_analyst(_agent_input):
        return {
            "agent": "incident_analyst",
            "title": "Bad",
            "severity": "high",
            "confidence": 0.9,
            "risk_factors": ["test"],
            "evidence_ids": ["ev1"],
            "timeline_event_ids": ["e1"],
            "conclusion": "Invalid certainty",
            "conclusion_certainty": "confirmed",  # Forbidden by contract!
            "evidence_sufficient": True,
            "limitations": [],
        }

    def spy_advisor(agent_input):
        nonlocal advisor_called
        advisor_called = True
        return mock_response_advisor(agent_input)

    reg = AgentRegistry(
        log_analyst=mock_log_analyst,
        correlation_agent=mock_correlation_agent,
        threat_hunter=mock_threat_hunter,
        incident_analyst=bad_incident_analyst,
        response_advisor=spy_advisor,
    )
    orch = InvestigationOrchestrator(
        registry=reg,
        config=NodeExecutionConfig(timeout_seconds=5.0, max_retries=0),
    )
    res = orch.start_investigation(
        investigation_id="inv-bad-ia",
        incident_id="inc-bad-ia",
        events=_sample_events(),
        evidence=_sample_evidence(),
    )
    assert advisor_called is False
    assert res.status == "failed"
    assert res.state["response_recommendations"] is None
    assert res.final_result is not None
    assert res.final_result["errors"][0]["stage"] == "incident_analyst"


# 11. Rejected recommendation is recorded
def test_rejected_recommendation_is_recorded():
    orch = InvestigationOrchestrator(
        registry=build_mock_registry(evidence_sufficient=True),
        config=NodeExecutionConfig(timeout_seconds=5.0, max_retries=0),
    )
    paused = orch.start_investigation(
        investigation_id="inv-reject",
        incident_id="inc-reject",
        events=_sample_events(),
        evidence=_sample_evidence(),
    )
    assert paused.interrupted is True

    rejected = orch.resume_approval(
        thread_id=paused.thread_id,
        decision="rejected",
        approved_by="analyst@sentinelx.local",
        rejection_reason="False positive confirmed by maintenance window.",
    )
    assert rejected.interrupted is False
    assert rejected.status == "rejected"
    assert rejected.final_result is not None
    assert rejected.final_result["execution_status"] == "rejected"
    assert rejected.final_result["human_approval_status"] == "rejected"
    assert rejected.final_result["human_approval"]["rejection_reason"] == (
        "False positive confirmed by maintenance window."
    )
    assert rejected.final_result["actions_executed"] == []


# 15. Missing agent implementation is clearly reported
def test_missing_agent_implementation_clearly_reported():
    # Empty registry: no teammates' agents registered
    orch = InvestigationOrchestrator(
        registry=AgentRegistry(),
        config=NodeExecutionConfig(timeout_seconds=5.0, max_retries=2),
    )
    res = orch.start_investigation(
        investigation_id="inv-missing",
        incident_id="inc-missing",
        events=_sample_events(),
        evidence=_sample_evidence(),
    )
    assert res.status == "failed"
    assert res.final_result is not None
    err = res.final_result["errors"][0]
    assert err["error_type"] == "AgentNotImplementedError"
    assert "log_analyst" in err["message"]


# Additional reliability checks: hallucinated reference rejected, duplicate run prevented, routing unit tests
def test_hallucinated_evidence_id_rejected():
    def hallucinating_log_analyst(_agent_input):
        return {
            "agent": "log_analyst",
            "event_classifications": [
                {
                    "event_id": "e1",
                    "classification": "authentication_failure",
                    "reason": "Test",
                    "evidence_ids": ["nonexistent-ev-999"],
                    "confidence": 0.9,
                }
            ],
            "summary": "Test",
            "uncertainties": [],
        }

    reg = AgentRegistry(log_analyst=hallucinating_log_analyst)
    orch = InvestigationOrchestrator(
        registry=reg,
        config=NodeExecutionConfig(timeout_seconds=5.0, max_retries=0),
    )
    res = orch.start_investigation(
        investigation_id="inv-hallucinate",
        incident_id="inc-hallucinate",
        events=_sample_events(),
        evidence=_sample_evidence(),
    )
    assert res.status == "failed"
    assert res.final_result is not None
    assert res.final_result["errors"][0]["error_type"] == "UnknownReferenceError"


def test_duplicate_investigation_thread_prevented():
    orch = InvestigationOrchestrator(
        registry=build_mock_registry(evidence_sufficient=False),
        config=NodeExecutionConfig(timeout_seconds=5.0, max_retries=0),
    )
    orch.start_investigation(
        investigation_id="inv-dup",
        incident_id="inc-dup",
        events=_sample_events(),
        evidence=_sample_evidence(),
    )
    with pytest.raises(DuplicateInvestigationError):
        orch.start_investigation(
            investigation_id="inv-dup",
            incident_id="inc-dup",
            events=_sample_events(),
            evidence=_sample_evidence(),
        )


def test_deterministic_routing_rules():
    assert (
        route_after_correlation(
            {
                "execution_status": "running",
                "correlated_groups": {"candidate_incident": False, "correlations": []},
            }
        )
        == "needs_review"
    )
    assert (
        route_after_incident_analyst({"execution_status": "running", "incident_analysis": None})
        == "finalize_failure"
    )
    assert (
        route_after_evidence_check(
            {
                "execution_status": "running",
                "needs_review": False,
                "incident_analysis": {"evidence_sufficient": True},
            }
        )
        == "response_advisor"
    )
    assert (
        route_after_human_approval(
            {"execution_status": "running", "human_approval_status": "pending", "human_approval": None}
        )
        == "finalize_failure"
    )


# ---- Audit Fix 1: Non-blocking timeout on deliberately blocking synchronous agent
def test_blocking_sync_agent_times_out_without_blocking_caller():
    def blocking_log_analyst(_agent_input):
        time.sleep(1.5)
        return mock_log_analyst(_agent_input)

    reg = AgentRegistry(
        log_analyst=blocking_log_analyst,
        correlation_agent=mock_correlation_agent,
        threat_hunter=mock_threat_hunter,
        incident_analyst=make_mock_incident_analyst(),
        response_advisor=mock_response_advisor,
    )
    orch = InvestigationOrchestrator(
        registry=reg,
        config=NodeExecutionConfig(timeout_seconds=0.1, max_retries=0),
    )

    started = time.monotonic()
    res = orch.start_investigation(
        investigation_id="inv-timeout",
        incident_id="inc-timeout",
        events=_sample_events(),
        evidence=_sample_evidence(),
    )
    elapsed = time.monotonic() - started

    assert elapsed < 0.8
    assert res.status == "failed"
    assert res.final_result is not None
    assert res.final_result["errors"][0]["error_type"] == "AgentTimeoutError"
    assert res.final_result["errors"][0]["stage"] == "log_analyst"


# ---- Audit Fix 2: Approval identity required when decision == 'approved'
@pytest.mark.parametrize("bad_approver", [None, "", "   ", "\t\n"])
def test_approval_rejects_missing_or_blank_identity(bad_approver):
    orch = InvestigationOrchestrator(
        registry=build_mock_registry(evidence_sufficient=True),
        config=NodeExecutionConfig(timeout_seconds=5.0, max_retries=0),
    )
    paused = orch.start_investigation(
        investigation_id=f"inv-bad-id-{bad_approver!r}",
        incident_id="inc-bad-id",
        events=_sample_events(),
        evidence=_sample_evidence(),
    )
    assert paused.interrupted is True

    with pytest.raises(ValueError, match="approved_by"):
        orch.resume_approval(
            thread_id=paused.thread_id,
            decision="approved",
            approved_by=bad_approver,
        )

    # Graph remains paused and has not published
    state = orch.get_state(paused.thread_id)
    assert state is not None
    assert state["final_result"] is None
    assert state["human_approval_status"] == "pending"


def test_direct_graph_resume_without_approver_cannot_reach_publish():
    orch = InvestigationOrchestrator(
        registry=build_mock_registry(evidence_sufficient=True),
        config=NodeExecutionConfig(timeout_seconds=5.0, max_retries=0),
    )
    paused = orch.start_investigation(
        investigation_id="inv-direct-bypass",
        incident_id="inc-direct-bypass",
        events=_sample_events(),
        evidence=_sample_evidence(),
    )
    raw = orch.graph.invoke(
        Command(resume={"decision": "approved", "approved_by": "   "}),
        {"configurable": {"thread_id": paused.thread_id}},
    )
    assert raw["execution_status"] == "failed"
    assert raw["human_approval_status"] == "pending"
    assert raw["final_result"]["execution_status"] == "failed"


def test_rejection_allowed_without_approver_identity():
    orch = InvestigationOrchestrator(
        registry=build_mock_registry(evidence_sufficient=True),
        config=NodeExecutionConfig(timeout_seconds=5.0, max_retries=0),
    )
    paused = orch.start_investigation(
        investigation_id="inv-reject-anon",
        incident_id="inc-reject-anon",
        events=_sample_events(),
        evidence=_sample_evidence(),
    )
    res = orch.resume_approval(
        thread_id=paused.thread_id,
        decision="rejected",
        approved_by=None,
        rejection_reason="Rejected by policy.",
    )
    assert res.status == "rejected"
    assert res.final_result is not None
    assert res.final_result["human_approval_status"] == "rejected"


# ---- Audit Fix 3: Exception sanitization (redact keys/tokens & truncate)
def test_exception_messages_sanitized_and_truncated():
    secret_key = "sk-testsecretkey1234567890"
    bearer_tok = "tok_secret_value_abcdef123456"
    long_tail = "x" * 400

    def leaky_log_analyst(_agent_input):
        raise RuntimeError(
            f"Upstream failed with Authorization: Bearer {bearer_tok} and api_key={secret_key} {long_tail}"
        )

    reg = AgentRegistry(log_analyst=leaky_log_analyst)
    orch = InvestigationOrchestrator(
        registry=reg,
        config=NodeExecutionConfig(timeout_seconds=5.0, max_retries=0),
    )
    res = orch.start_investigation(
        investigation_id="inv-secret-leak",
        incident_id="inc-secret-leak",
        events=_sample_events(),
        evidence=_sample_evidence(),
    )

    assert res.status == "failed"
    assert res.final_result is not None
    err = res.final_result["errors"][0]
    assert err["error_type"] == "RuntimeError"
    assert err["stage"] == "log_analyst"
    assert secret_key not in err["message"]
    assert bearer_tok not in err["message"]
    assert "[REDACTED]" in err["message"]
    assert len(err["message"]) <= 300


# ---- Audit Fix 5: Benign warnings keep 'completed'; non-fatal errors yield 'partial'
def test_publish_result_benign_warning_stays_completed_while_error_yields_partial():
    nodes = create_nodes(build_mock_registry())
    publish_node = nodes["publish_result"]

    base_state = {
        "investigation_id": "inv-pub",
        "incident_id": "inc-pub",
        "original_events": _sample_events(),
        "normalized_events": _sample_events(),
        "evidence_references": _sample_evidence(),
        "classified_events": None,
        "correlated_groups": None,
        "attack_hypotheses": None,
        "incident_analysis": None,
        "response_recommendations": None,
        "investigation_timeline": [],
        "current_stage": "human_approval",
        "execution_status": "running",
        "errors": [],
        "warnings": [{"stage": "validate_input", "code": "BENIGN_NOTE", "message": "Benign warning"}],
        "needs_review": False,
        "review_reasons": [],
        "human_approval_status": "approved",
        "human_approval": {"decision": "approved", "approved_by": "analyst@sentinelx.local"},
        "final_result": None,
    }

    completed_out = publish_node(base_state)
    assert completed_out["execution_status"] == "completed"
    assert completed_out["final_result"]["execution_status"] == "completed"
    assert len(completed_out["final_result"]["warnings"]) == 1

    with_nonfatal_error = dict(base_state)
    with_nonfatal_error["errors"] = [
        {"stage": "enrichment", "error_type": "WarningError", "message": "Non-fatal", "attempt": 1}
    ]
    partial_out = publish_node(with_nonfatal_error)
    assert partial_out["execution_status"] == "partial"
    assert partial_out["final_result"]["execution_status"] == "partial"
