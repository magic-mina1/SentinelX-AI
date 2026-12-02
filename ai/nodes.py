"""
LangGraph node implementations for SentinelX AI investigation orchestration.

Nodes coordinate injected agent callables, enforce Pydantic + referential
integrity contracts, handle timeouts/retries/errors safely, and pause at the
Human-in-the-Loop approval checkpoint without ever auto-executing actions.
"""
from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
from dataclasses import dataclass
import inspect
import logging
import os
import re
import time
from typing import Any

from langgraph.types import interrupt
from pydantic import ValidationError

from ai.interfaces import (
    AgentContractError,
    AgentName,
    AgentNotImplementedError,
    AgentRegistry,
    AgentTimeoutError,
    get_expected_output_type,
)
from ai.schemas.outputs import (
    AgentInput,
    EventContext,
    EvidenceItem,
    UnknownReferenceError,
    validate_references,
)
from ai.state import (
    FinalInvestigationResult,
    HumanApprovalRecord,
    InvestigationState,
    append_error,
    append_timeline,
    append_warning,
    utcnow_iso,
)

logger = logging.getLogger("sentinelx.ai.orchestrator")


@dataclass(frozen=True)
class NodeExecutionConfig:
    """Runtime execution bounds for agent nodes."""

    timeout_seconds: float = 30.0
    max_retries: int = 2
    retry_backoff_seconds: float = 0.05

    @classmethod
    def from_env(cls) -> NodeExecutionConfig:
        timeout = float(os.getenv("LLM_TIMEOUT_SECONDS", "30"))
        retries = int(os.getenv("LLM_MAX_RETRIES", "2"))
        return cls(
            timeout_seconds=max(0.1, timeout),
            max_retries=max(0, retries),
        )


_MAX_ERROR_LENGTH = 300

_SECRET_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?i)\bbearer\s+[A-Za-z0-9\-._~+/]+=*"), "Bearer [REDACTED]"),
    (re.compile(r"(?i)(authorization\s*[:=]\s*)(['\"]?)[^\s,'\";]+"), r"\1\2[REDACTED]"),
    (
        re.compile(
            r"(?i)((?:api[_-]?key|secret|token|password|passwd|credential|auth[_-]?token)\s*[:=]\s*)(['\"]?)[^\s,'\";]+"
        ),
        r"\1\2[REDACTED]",
    ),
    (re.compile(r"\b(?:sk|rk|pk)-[A-Za-z0-9\-_]{8,}\b"), "[REDACTED_KEY]"),
    (re.compile(r"\bAIza[0-9A-Za-z\-_]{10,}\b"), "[REDACTED_KEY]"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{10,}\b"), "[REDACTED_KEY]"),
    (re.compile(r"\bxox[baprs]-[A-Za-z0-9\-]{8,}\b"), "[REDACTED_KEY]"),
)


def sanitize_error_message(message: str, max_length: int = _MAX_ERROR_LENGTH) -> str:
    """Redact potential credentials/tokens and truncate error text for safe state persistence."""
    cleaned = str(message)
    for pattern, replacement in _SECRET_PATTERNS:
        cleaned = pattern.sub(replacement, cleaned)
    cleaned = " ".join(cleaned.splitlines()).strip()
    if len(cleaned) > max_length:
        return cleaned[: max_length - 3] + "..."
    return cleaned


def _run_in_nonblocking_thread(fn: Any, *args: Any, timeout_seconds: float, agent_name: str) -> Any:
    """
    Execute ``fn(*args)`` in a single-worker pool without blocking on shutdown if timed out.

    Limitation: Python cannot forcibly terminate an already-running synchronous thread.
    Using ``shutdown(wait=False, cancel_futures=True)`` ensures the orchestrator returns
    promptly on timeout instead of hanging on ``ThreadPoolExecutor.__exit__``. External
    LLM/HTTP clients must still configure provider/network-level timeouts.
    """
    pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="sentinelx-agent")
    future = pool.submit(fn, *args)
    try:
        return future.result(timeout=timeout_seconds)
    except FuturesTimeoutError as exc:
        future.cancel()
        pool.shutdown(wait=False, cancel_futures=True)
        raise AgentTimeoutError(agent_name, timeout_seconds) from exc
    finally:
        pool.shutdown(wait=False)


def _call_with_timeout(fn: Any, agent_input: AgentInput, timeout_seconds: float, agent_name: str) -> Any:
    """
    Invoke a sync or async agent callable with a strict orchestration timeout.

    Provider-level/network-level timeouts should also be configured inside LLM agents
    because Python cannot hard-cancel arbitrary blocking synchronous code.
    """
    if inspect.iscoroutinefunction(fn):
        async def _run_coro() -> Any:
            return await asyncio.wait_for(fn(agent_input), timeout=timeout_seconds)

        try:
            asyncio.get_running_loop()
            return _run_in_nonblocking_thread(
                lambda: asyncio.run(_run_coro()),
                timeout_seconds=timeout_seconds + 0.2,
                agent_name=agent_name,
            )
        except RuntimeError:
            try:
                return asyncio.run(_run_coro())
            except TimeoutError as exc:
                raise AgentTimeoutError(agent_name, timeout_seconds) from exc

    result = _run_in_nonblocking_thread(
        fn,
        agent_input,
        timeout_seconds=timeout_seconds,
        agent_name=agent_name,
    )

    if inspect.isawaitable(result):
        async def _await_res() -> Any:
            return await asyncio.wait_for(result, timeout=timeout_seconds)

        try:
            asyncio.get_running_loop()
            return _run_in_nonblocking_thread(
                lambda: asyncio.run(_await_res()),
                timeout_seconds=timeout_seconds + 0.2,
                agent_name=agent_name,
            )
        except RuntimeError:
            try:
                return asyncio.run(_await_res())
            except TimeoutError as exc:
                raise AgentTimeoutError(agent_name, timeout_seconds) from exc

    return result


def _build_agent_input(state: InvestigationState) -> AgentInput:
    """Construct validated ``AgentInput`` from current state without mutating original_events."""
    prior_outputs: dict[str, Any] = {}
    if state.get("classified_events") is not None:
        prior_outputs["log_analyst"] = state["classified_events"]
    if state.get("correlated_groups") is not None:
        prior_outputs["correlation_agent"] = state["correlated_groups"]
    if state.get("attack_hypotheses") is not None:
        prior_outputs["threat_hunter"] = state["attack_hypotheses"]
    if state.get("incident_analysis") is not None:
        prior_outputs["incident_analyst"] = state["incident_analysis"]

    return AgentInput(
        incident_id=state["incident_id"],
        events=[EventContext.model_validate(e) for e in state["normalized_events"]],
        evidence=[EvidenceItem.model_validate(ev) for ev in state["evidence_references"]],
        prior_outputs=prior_outputs,
    )


def _execute_agent_stage(
    *,
    state: InvestigationState,
    registry: AgentRegistry,
    config: NodeExecutionConfig,
    agent_name: AgentName,
) -> tuple[dict[str, Any] | None, list[dict[str, Any]], list[dict[str, Any]]]:
    """
    Execute an injected agent with timeout, bounded retries, schema validation,
    and anti-hallucination reference checking.

    Returns ``(validated_output_dict | None, updated_errors, updated_warnings)``.
    """
    errors = list(state.get("errors", []))
    warnings = list(state.get("warnings", []))

    try:
        agent_fn = registry.get(agent_name)
    except AgentNotImplementedError as exc:
        logger.warning("Missing agent implementation for stage=%s investigation_id=%s", agent_name, state["investigation_id"])
        errors = append_error(
            state,
            stage=agent_name,
            error_type="AgentNotImplementedError",
            message=str(exc),
            attempt=1,
            recoverable=False,
        )
        return None, errors, warnings

    try:
        agent_input = _build_agent_input(state)
    except ValidationError as exc:
        errors = append_error(
            state,
            stage=agent_name,
            error_type="InputValidationError",
            message=sanitize_error_message(f"Invalid AgentInput for '{agent_name}': {exc}"),
            attempt=1,
            recoverable=False,
        )
        return None, errors, warnings

    known_event_ids = {ev.id for ev in agent_input.events}
    known_evidence_ids = {ev.id for ev in agent_input.evidence}
    expected_model = get_expected_output_type(agent_name)

    total_attempts = 1 + config.max_retries
    last_error_type = "AgentExecutionError"
    last_error_msg = "Unknown error"

    for attempt in range(1, total_attempts + 1):
        try:
            raw_output = _call_with_timeout(agent_fn, agent_input, config.timeout_seconds, agent_name)
            validated = expected_model.model_validate(raw_output)
            validate_references(validated, known_event_ids, known_evidence_ids)
            return validated.model_dump(mode="json"), errors, warnings
        except (ValidationError, UnknownReferenceError, AgentContractError) as exc:
            last_error_type = type(exc).__name__
            last_error_msg = sanitize_error_message(str(exc))
            logger.warning(
                "Contract/reference failure stage=%s attempt=%d/%d investigation_id=%s: %s",
                agent_name,
                attempt,
                total_attempts,
                state["investigation_id"],
                last_error_type,
            )
            # Allow at most 1 retry on contract/reference errors, then fail cleanly.
            if attempt >= min(2, total_attempts):
                break
        except (TimeoutError, AgentTimeoutError) as exc:
            last_error_type = "AgentTimeoutError"
            last_error_msg = sanitize_error_message(str(exc))
            logger.warning(
                "Timeout stage=%s attempt=%d/%d investigation_id=%s",
                agent_name,
                attempt,
                total_attempts,
                state["investigation_id"],
            )
        except Exception as exc:  # noqa: BLE001 - intentional boundary catch for node reliability
            last_error_type = type(exc).__name__
            last_error_msg = sanitize_error_message(str(exc))
            logger.error(
                "Unexpected failure stage=%s attempt=%d/%d investigation_id=%s error_type=%s detail=%s",
                agent_name,
                attempt,
                total_attempts,
                state["investigation_id"],
                last_error_type,
                last_error_msg,
            )

        if attempt < total_attempts and config.retry_backoff_seconds > 0:
            time.sleep(config.retry_backoff_seconds)

    errors.append(
        {
            "stage": agent_name,
            "error_type": last_error_type,
            "message": last_error_msg,
            "attempt": attempt,
            "recoverable": False,
            "timestamp": utcnow_iso(),
        }
    )
    return None, errors, warnings


def _build_final_result(
    state: InvestigationState,
    *,
    execution_status: str,
    human_approval_status: str | None = None,
    needs_review: bool | None = None,
    review_reasons: list[str] | None = None,
) -> dict[str, Any]:
    """Assemble ``FinalInvestigationResult`` without ever fabricating missing outputs."""
    return FinalInvestigationResult(
        investigation_id=state["investigation_id"],
        incident_id=state["incident_id"],
        execution_status=execution_status,  # type: ignore[arg-type]
        human_approval_status=human_approval_status or state.get("human_approval_status", "not_required"),  # type: ignore[arg-type]
        needs_review=state.get("needs_review", False) if needs_review is None else needs_review,
        review_reasons=list(state.get("review_reasons", [])) if review_reasons is None else review_reasons,
        classified_events=state.get("classified_events"),
        correlated_groups=state.get("correlated_groups"),
        attack_hypotheses=state.get("attack_hypotheses"),
        incident_analysis=state.get("incident_analysis"),
        response_recommendations=state.get("response_recommendations"),
        human_approval=state.get("human_approval"),
        actions_executed=[],  # Orchestrator NEVER executes actions automatically
        errors=list(state.get("errors", [])),
        warnings=list(state.get("warnings", [])),
    ).model_dump(mode="json")


def create_nodes(registry: AgentRegistry, config: NodeExecutionConfig | None = None) -> dict[str, Any]:
    """Build all LangGraph node callables bound to ``registry`` and ``config``."""
    cfg = config or NodeExecutionConfig.from_env()

    def validate_input_node(state: InvestigationState) -> dict[str, Any]:
        events = state.get("normalized_events") or []
        if not events:
            errors = append_error(
                state,
                stage="validate_input",
                error_type="EmptyInputError",
                message="No security events provided for investigation.",
                recoverable=False,
            )
            return {
                "current_stage": "validate_input",
                "execution_status": "failed",
                "errors": errors,
                "investigation_timeline": append_timeline(
                    state,
                    stage="validate_input",
                    status="failed",
                    message="Investigation rejected: no security events provided.",
                ),
            }

        try:
            validated_events = [EventContext.model_validate(e).model_dump(mode="json") for e in events]
            validated_evidence = [
                EvidenceItem.model_validate(ev).model_dump(mode="json")
                for ev in (state.get("evidence_references") or [])
            ]
        except ValidationError as exc:
            errors = append_error(
                state,
                stage="validate_input",
                error_type="InputValidationError",
                message=sanitize_error_message(f"Invalid input telemetry or evidence schema: {exc}"),
                recoverable=False,
            )
            return {
                "current_stage": "validate_input",
                "execution_status": "failed",
                "errors": errors,
                "investigation_timeline": append_timeline(
                    state,
                    stage="validate_input",
                    status="failed",
                    message="Input validation failed.",
                ),
            }

        warnings = list(state.get("warnings", []))
        if not validated_evidence:
            warnings = append_warning(
                state,
                stage="validate_input",
                code="EMPTY_EVIDENCE_CATALOG",
                message="Evidence catalog is empty; downstream agents require evidence_ids.",
            )

        return {
            "normalized_events": validated_events,
            "evidence_references": validated_evidence,
            "current_stage": "validate_input",
            "execution_status": "running",
            "warnings": warnings,
            "investigation_timeline": append_timeline(
                state,
                stage="validate_input",
                status="completed",
                message=f"Validated {len(validated_events)} event(s) and {len(validated_evidence)} evidence item(s).",
            ),
        }

    def log_analyst_node(state: InvestigationState) -> dict[str, Any]:
        output, errors, warnings = _execute_agent_stage(
            state=state,
            registry=registry,
            config=cfg,
            agent_name="log_analyst",
        )
        if output is None:
            return {
                "current_stage": "log_analyst",
                "execution_status": "failed",
                "errors": errors,
                "warnings": warnings,
                "investigation_timeline": append_timeline(
                    state,
                    stage="log_analyst",
                    status="failed",
                    message="Log Analyst failed.",
                ),
            }
        return {
            "classified_events": output,
            "current_stage": "log_analyst",
            "execution_status": "running",
            "errors": errors,
            "warnings": warnings,
            "investigation_timeline": append_timeline(
                state,
                stage="log_analyst",
                status="completed",
                message=f"Log Analyst classified {len(output.get('event_classifications', []))} event(s).",
            ),
        }

    def correlation_node(state: InvestigationState) -> dict[str, Any]:
        output, errors, warnings = _execute_agent_stage(
            state=state,
            registry=registry,
            config=cfg,
            agent_name="correlation_agent",
        )
        if output is None:
            return {
                "current_stage": "correlation_agent",
                "execution_status": "failed",
                "errors": errors,
                "warnings": warnings,
                "investigation_timeline": append_timeline(
                    state,
                    stage="correlation_agent",
                    status="failed",
                    message="Correlation Engine failed.",
                ),
            }

        review_reasons = list(state.get("review_reasons", []))
        needs_review = state.get("needs_review", False)
        if not output.get("candidate_incident", False) and not output.get("correlations"):
            needs_review = True
            review_reasons.append("Correlation produced no correlated groups and candidate_incident=False.")

        return {
            "correlated_groups": output,
            "current_stage": "correlation_agent",
            "execution_status": "running",
            "needs_review": needs_review,
            "review_reasons": review_reasons,
            "errors": errors,
            "warnings": warnings,
            "investigation_timeline": append_timeline(
                state,
                stage="correlation_agent",
                status="completed",
                message=f"Correlation produced {len(output.get('correlations', []))} group(s).",
            ),
        }

    def threat_hunter_node(state: InvestigationState) -> dict[str, Any]:
        output, errors, warnings = _execute_agent_stage(
            state=state,
            registry=registry,
            config=cfg,
            agent_name="threat_hunter",
        )
        if output is None:
            return {
                "current_stage": "threat_hunter",
                "execution_status": "failed",
                "errors": errors,
                "warnings": warnings,
                "investigation_timeline": append_timeline(
                    state,
                    stage="threat_hunter",
                    status="failed",
                    message="Threat Hunter failed.",
                ),
            }
        return {
            "attack_hypotheses": output,
            "current_stage": "threat_hunter",
            "execution_status": "running",
            "errors": errors,
            "warnings": warnings,
            "investigation_timeline": append_timeline(
                state,
                stage="threat_hunter",
                status="completed",
                message=f"Threat Hunter generated {len(output.get('hypotheses', []))} hypothesis/hypotheses.",
            ),
        }

    def incident_analyst_node(state: InvestigationState) -> dict[str, Any]:
        output, errors, warnings = _execute_agent_stage(
            state=state,
            registry=registry,
            config=cfg,
            agent_name="incident_analyst",
        )
        if output is None:
            return {
                "current_stage": "incident_analyst",
                "execution_status": "failed",
                "errors": errors,
                "warnings": warnings,
                "investigation_timeline": append_timeline(
                    state,
                    stage="incident_analyst",
                    status="failed",
                    message="Incident Analyst failed or produced invalid output.",
                ),
            }
        return {
            "incident_analysis": output,
            "current_stage": "incident_analyst",
            "execution_status": "running",
            "errors": errors,
            "warnings": warnings,
            "investigation_timeline": append_timeline(
                state,
                stage="incident_analyst",
                status="completed",
                message=f"Incident Analyst completed (evidence_sufficient={output.get('evidence_sufficient')}).",
            ),
        }

    def evidence_sufficiency_node(state: InvestigationState) -> dict[str, Any]:
        analysis = state.get("incident_analysis")
        if not analysis:
            errors = append_error(
                state,
                stage="evidence_check",
                error_type="MissingIncidentAnalysisError",
                message="Cannot check evidence sufficiency without valid incident_analysis.",
                recoverable=False,
            )
            return {
                "current_stage": "evidence_check",
                "execution_status": "failed",
                "errors": errors,
                "investigation_timeline": append_timeline(
                    state,
                    stage="evidence_check",
                    status="failed",
                    message="Evidence sufficiency check failed: missing incident analysis.",
                ),
            }

        sufficient = bool(analysis.get("evidence_sufficient", False)) and bool(analysis.get("evidence_ids"))
        review_reasons = list(state.get("review_reasons", []))
        if not sufficient:
            limitations = analysis.get("limitations") or []
            reason = (
                "Insufficient evidence reported by Incident Analyst"
                + (f": {'; '.join(limitations)}" if limitations else ".")
            )
            review_reasons.append(reason)

        return {
            "current_stage": "evidence_check",
            "needs_review": not sufficient,
            "review_reasons": review_reasons,
            "investigation_timeline": append_timeline(
                state,
                stage="evidence_check",
                status="completed",
                message=f"Evidence sufficiency check: sufficient={sufficient}.",
            ),
        }

    def needs_review_node(state: InvestigationState) -> dict[str, Any]:
        review_reasons = list(state.get("review_reasons", []))
        if not review_reasons:
            review_reasons.append("Investigation flagged for human analyst review.")
        timeline = append_timeline(
            state,
            stage="needs_review",
            status="completed",
            message="Routed to Needs Review; response recommendations skipped.",
            metadata={"reasons": review_reasons},
        )
        updated = dict(state)
        updated["review_reasons"] = review_reasons
        final_result = _build_final_result(
            updated,  # type: ignore[arg-type]
            execution_status="needs_review",
            needs_review=True,
            review_reasons=review_reasons,
        )
        return {
            "current_stage": "needs_review",
            "execution_status": "needs_review",
            "needs_review": True,
            "review_reasons": review_reasons,
            "human_approval_status": "not_required",
            "investigation_timeline": timeline,
            "final_result": final_result,
        }

    def response_advisor_node(state: InvestigationState) -> dict[str, Any]:
        output, errors, warnings = _execute_agent_stage(
            state=state,
            registry=registry,
            config=cfg,
            agent_name="response_advisor",
        )
        if output is None:
            return {
                "current_stage": "response_advisor",
                "execution_status": "failed",
                "errors": errors,
                "warnings": warnings,
                "investigation_timeline": append_timeline(
                    state,
                    stage="response_advisor",
                    status="failed",
                    message="Response Advisor failed.",
                ),
            }
        return {
            "response_recommendations": output,
            "current_stage": "response_advisor",
            "execution_status": "waiting_approval",
            "human_approval_status": "pending",
            "errors": errors,
            "warnings": warnings,
            "investigation_timeline": append_timeline(
                state,
                stage="response_advisor",
                status="completed",
                message=f"Response Advisor proposed {len(output.get('recommended_actions', []))} action(s) pending approval.",
            ),
        }

    def human_approval_node(state: InvestigationState) -> dict[str, Any]:
        recs = state.get("response_recommendations") or {}
        actions = recs.get("recommended_actions", [])

        # Pause graph execution via LangGraph interrupt until an explicit human decision arrives.
        decision_payload = interrupt(
            {
                "type": "human_approval_required",
                "investigation_id": state["investigation_id"],
                "incident_id": state["incident_id"],
                "recommended_actions": actions,
                "do_not_execute": recs.get("do_not_execute", []),
                "message": "Explicit human approval is required before finalizing response recommendations.",
            }
        )

        if not isinstance(decision_payload, dict) or decision_payload.get("decision") not in {"approved", "rejected"}:
            errors = append_error(
                state,
                stage="human_approval",
                error_type="InvalidApprovalDecisionError",
                message="Approval resume payload must explicitly specify decision='approved' or 'rejected'.",
                recoverable=False,
            )
            return {
                "current_stage": "human_approval",
                "execution_status": "failed",
                "human_approval_status": "pending",
                "errors": errors,
                "investigation_timeline": append_timeline(
                    state,
                    stage="human_approval",
                    status="failed",
                    message="Invalid human approval payload received; approval not granted.",
                ),
            }

        try:
            record = HumanApprovalRecord.model_validate(decision_payload)
        except ValidationError as exc:
            errors = append_error(
                state,
                stage="human_approval",
                error_type="InvalidApprovalDecisionError",
                message=sanitize_error_message(f"Approval record validation failed: {exc}"),
                recoverable=False,
            )
            return {
                "current_stage": "human_approval",
                "execution_status": "failed",
                "human_approval_status": "pending",
                "errors": errors,
                "investigation_timeline": append_timeline(
                    state,
                    stage="human_approval",
                    status="failed",
                    message="Human approval record failed validation.",
                ),
            }

        record_dict = record.model_dump(mode="json")
        return {
            "current_stage": "human_approval",
            "human_approval_status": record.decision,
            "human_approval": record_dict,
            "execution_status": "running",
            "investigation_timeline": append_timeline(
                state,
                stage="human_approval",
                status="resumed",
                message=f"Human approval decision recorded: {record.decision}.",
                metadata={"approved_by": record.approved_by},
            ),
        }

    def publish_result_node(state: InvestigationState) -> dict[str, Any]:
        # Defense in depth: never publish without verified explicit approval.
        approval = state.get("human_approval") or {}
        if state.get("human_approval_status") != "approved" or approval.get("decision") != "approved":
            errors = append_error(
                state,
                stage="publish_result",
                error_type="ApprovalRequiredError",
                message="Refused to publish result without explicit human approval.",
                recoverable=False,
            )
            return {
                "current_stage": "publish_result",
                "execution_status": "failed",
                "errors": errors,
                "investigation_timeline": append_timeline(
                    state,
                    stage="publish_result",
                    status="failed",
                    message="Blocked publish_result: human approval missing.",
                ),
            }

        # Benign warnings are preserved in final_result["warnings"] without
        # downgrading a completed investigation to "partial"; only non-fatal
        # errors trigger "partial".
        status = "partial" if state.get("errors") else "completed"
        timeline = append_timeline(
            state,
            stage="publish_result",
            status="completed",
            message="Investigation result finalized with human approval (no actions auto-executed).",
        )
        final_result = _build_final_result(
            state,
            execution_status=status,
            human_approval_status="approved",
        )
        return {
            "current_stage": "publish_result",
            "execution_status": status,
            "investigation_timeline": timeline,
            "final_result": final_result,
        }

    def record_rejection_node(state: InvestigationState) -> dict[str, Any]:
        timeline = append_timeline(
            state,
            stage="record_rejection",
            status="completed",
            message="Response recommendations rejected by human reviewer.",
        )
        final_result = _build_final_result(
            state,
            execution_status="rejected",
            human_approval_status="rejected",
        )
        return {
            "current_stage": "record_rejection",
            "execution_status": "rejected",
            "human_approval_status": "rejected",
            "investigation_timeline": timeline,
            "final_result": final_result,
        }

    def finalize_failure_node(state: InvestigationState) -> dict[str, Any]:
        timeline = append_timeline(
            state,
            stage="finalize_failure",
            status="failed",
            message="Investigation terminated with errors.",
        )
        final_result = _build_final_result(
            state,
            execution_status="failed",
        )
        return {
            "current_stage": "finalize_failure",
            "execution_status": "failed",
            "investigation_timeline": timeline,
            "final_result": final_result,
        }

    return {
        "validate_input": validate_input_node,
        "log_analyst": log_analyst_node,
        "correlation_agent": correlation_node,
        "threat_hunter": threat_hunter_node,
        "incident_analyst": incident_analyst_node,
        "evidence_check": evidence_sufficiency_node,
        "needs_review": needs_review_node,
        "response_advisor": response_advisor_node,
        "human_approval": human_approval_node,
        "publish_result": publish_result_node,
        "record_rejection": record_rejection_node,
        "finalize_failure": finalize_failure_node,
    }
