"""
High-level orchestrator entrypoint for SentinelX AI investigations.

Manages graph lifecycle, thread IDs for LangGraph checkpoints, duplicate-run
prevention, and Human-in-the-Loop pause/resume operations.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from threading import Lock
from typing import Any, Literal

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from ai.graph import build_investigation_graph
from ai.interfaces import AgentRegistry
from ai.nodes import NodeExecutionConfig, sanitize_error_message
from ai.state import InvestigationState, create_initial_state, utcnow_iso

logger = logging.getLogger("sentinelx.ai.orchestrator")


class DuplicateInvestigationError(RuntimeError):
    """Raised when attempting to start a duplicate investigation run on an active thread."""


@dataclass(frozen=True)
class OrchestratorRunResult:
    """Structured result returned by ``InvestigationOrchestrator``."""

    investigation_id: str
    thread_id: str
    status: str
    interrupted: bool
    interrupt_payload: Any | None
    state: dict[str, Any]
    final_result: dict[str, Any] | None


class InvestigationOrchestrator:
    """Coordinates SentinelX AI investigations using a compiled LangGraph workflow."""

    def __init__(
        self,
        registry: AgentRegistry | None = None,
        *,
        checkpointer: BaseCheckpointSaver[Any] | None = None,
        config: NodeExecutionConfig | None = None,
    ) -> None:
        self.registry = registry or AgentRegistry()
        self.checkpointer = checkpointer if checkpointer is not None else MemorySaver()
        self.config = config or NodeExecutionConfig.from_env()
        self.graph = build_investigation_graph(
            self.registry,
            checkpointer=self.checkpointer,
            config=self.config,
        )
        self._lock = Lock()
        self._seen_threads: set[str] = set()

    def start_investigation(
        self,
        *,
        investigation_id: str,
        incident_id: str,
        events: list[dict[str, Any]],
        evidence: list[dict[str, Any]] | None = None,
        normalized_events: list[dict[str, Any]] | None = None,
        thread_id: str | None = None,
        allow_duplicate: bool = False,
    ) -> OrchestratorRunResult:
        """
        Start a new investigation run.

        May pause at ``human_approval`` (``interrupted=True``) when Response Advisor
        proposes actions requiring human authorization.
        """
        effective_thread_id = thread_id or f"inv-{investigation_id}"

        with self._lock:
            if not allow_duplicate and effective_thread_id in self._seen_threads:
                raise DuplicateInvestigationError(
                    f"Investigation thread '{effective_thread_id}' has already been started."
                )
            self._seen_threads.add(effective_thread_id)

        initial_state: InvestigationState = create_initial_state(
            investigation_id=investigation_id,
            incident_id=incident_id,
            original_events=events,
            normalized_events=normalized_events,
            evidence_references=evidence,
        )

        run_config = {"configurable": {"thread_id": effective_thread_id}}
        try:
            raw_state = self.graph.invoke(initial_state, run_config)
        except Exception as exc:
            safe_msg = sanitize_error_message(str(exc))
            logger.error(
                "Unhandled orchestrator error for investigation_id=%s error_type=%s detail=%s",
                investigation_id,
                type(exc).__name__,
                safe_msg,
            )
            fallback_state = dict(initial_state)
            fallback_state["execution_status"] = "failed"
            fallback_state["errors"] = [
                {
                    "stage": "orchestrator",
                    "error_type": type(exc).__name__,
                    "message": safe_msg,
                    "attempt": 1,
                    "recoverable": False,
                    "timestamp": utcnow_iso(),
                }
            ]
            return OrchestratorRunResult(
                investigation_id=investigation_id,
                thread_id=effective_thread_id,
                status="failed",
                interrupted=False,
                interrupt_payload=None,
                state=fallback_state,
                final_result=None,
            )

        return self._to_run_result(investigation_id, effective_thread_id, raw_state)

    def resume_approval(
        self,
        *,
        thread_id: str,
        decision: Literal["approved", "rejected"],
        approved_by: str | None = None,
        approved_actions: list[str] | None = None,
        rejection_reason: str | None = None,
        notes: str | None = None,
    ) -> OrchestratorRunResult:
        """
        Resume a paused investigation with an explicit human approval or rejection.

        Note on identity: ``approved_by`` should come from the authenticated Backend
        RBAC layer (``analyst`` or ``admin``). The orchestrator records whatever
        verified identity is passed and never invents one.
        """
        snapshot = self.graph.get_state({"configurable": {"thread_id": thread_id}})
        if not snapshot or not snapshot.values:
            raise KeyError(f"No checkpointed investigation state found for thread_id='{thread_id}'.")

        inv_id = snapshot.values.get("investigation_id", "")
        if not snapshot.next:
            raise RuntimeError(f"Investigation thread '{thread_id}' is not paused awaiting approval.")

        if decision == "approved" and (not isinstance(approved_by, str) or not approved_by.strip()):
            raise ValueError("approved_by must be a non-empty identity when decision is 'approved'.")

        normalized_approver = (
            approved_by.strip() if isinstance(approved_by, str) and approved_by.strip() else None
        )

        resume_payload = {
            "decision": decision,
            "approved_by": normalized_approver,
            "approved_at": utcnow_iso(),
            "approved_actions": approved_actions or [],
            "rejection_reason": rejection_reason,
            "notes": notes,
        }
        run_config = {"configurable": {"thread_id": thread_id}}
        raw_state = self.graph.invoke(Command(resume=resume_payload), run_config)
        return self._to_run_result(inv_id, thread_id, raw_state)

    def get_state(self, thread_id: str) -> dict[str, Any] | None:
        """Inspect the current checkpointed state for ``thread_id``."""
        snapshot = self.graph.get_state({"configurable": {"thread_id": thread_id}})
        if not snapshot or not snapshot.values:
            return None
        return dict(snapshot.values)

    @staticmethod
    def _to_run_result(
        investigation_id: str,
        thread_id: str,
        raw_state: dict[str, Any],
    ) -> OrchestratorRunResult:
        interrupts = raw_state.get("__interrupt__")
        interrupted = bool(interrupts)
        interrupt_payload = (
            interrupts[0].value if interrupted and hasattr(interrupts[0], "value") else interrupts
        )

        clean_state = {k: v for k, v in raw_state.items() if k != "__interrupt__"}
        status = "waiting_approval" if interrupted else clean_state.get("execution_status", "unknown")
        if interrupted:
            clean_state["execution_status"] = "waiting_approval"

        return OrchestratorRunResult(
            investigation_id=investigation_id,
            thread_id=thread_id,
            status=status,
            interrupted=interrupted,
            interrupt_payload=interrupt_payload,
            state=clean_state,
            final_result=clean_state.get("final_result"),
        )
