"""Services for investigations, SSE streaming, approvals, closing, automation, and dashboard."""

import json
import logging
from collections.abc import AsyncGenerator
from contextlib import aclosing
from datetime import UTC, datetime
from time import monotonic
from typing import Any
from uuid import UUID

from anyio import CancelScope
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError

from app.core.config import get_settings
from app.core.errors import AppError
from app.integrations.n8n_client import N8nClient
from app.integrations.soc_references import retrieve_soc_references
from app.models.investigations import (
    AgentRun,
    AttackTechnique,
    AutomationRun,
    Evidence,
    Investigation,
    ResponseAction,
)
from app.repositories.event_repository import EventRepository
from app.repositories.investigation_repository import InvestigationRepository
from app.schemas.investigations import (
    ApprovalRequest,
    AutomationCallbackRequest,
    AutomationCallbackResponse,
    AutomationTriggerRequest,
    AutomationTriggerResponse,
    CloseIncidentRequest,
    ContainIncidentRequest,
    DashboardSummaryResponse,
    IncidentTimelineResponse,
    InvestigateTriggerResponse,
    InvestigationDetailResponse,
    ResponseActionOut,
    TimelineEntry,
)

logger = logging.getLogger(__name__)


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _as_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


class AutomationService:
    """Triggers n8n workflows idempotently and tracks automation_runs."""

    def __init__(self, inv_repo: InvestigationRepository) -> None:
        self.inv_repo = inv_repo
        self.n8n = N8nClient()

    @staticmethod
    def _validate_existing_run(run: AutomationRun, req: AutomationTriggerRequest) -> None:
        if (
            run.incident_id != req.incident_id
            or run.workflow_name != req.workflow_name
            or run.response_action_id != req.response_action_id
        ):
            raise AppError(
                status_code=409,
                code="IDEMPOTENCY_CONFLICT",
                message="The key belongs to another workflow request",
            )

    async def trigger(self, req: AutomationTriggerRequest) -> AutomationTriggerResponse:
        incident = await EventRepository(self.inv_repo.session).get_incident_by_id(req.incident_id)
        if incident is None:
            raise AppError(status_code=404, code="NOT_FOUND", message="Incident not found")

        key = req.idempotency_key
        action = None
        if req.workflow_name == "workflow_b_approval":
            action = (
                await self.inv_repo.get_response_action(req.response_action_id, req.incident_id)
                if req.response_action_id
                else None
            )
            if action is None or action.approval_status != "approved":
                raise AppError(
                    status_code=409,
                    code="APPROVAL_REQUIRED",
                    message="An approved response action is required",
                )
            key = f"approval-{action.id}"
        elif req.response_action_id is not None:
            raise AppError(
                status_code=422,
                code="INVALID_ACTION",
                message="Only the approval workflow accepts a response action",
            )
        elif req.workflow_name == "workflow_c_lifecycle":
            if incident.status not in {"contained", "closed"}:
                raise AppError(
                    status_code=409, code="INCIDENT_OPEN", message="The incident must be contained or closed"
                )
            key = f"close-{incident.id}" if incident.status == "closed" else f"contain-{incident.id}"

        existing = await self.inv_repo.get_automation_by_idempotency_key(key)
        if existing is not None:
            self._validate_existing_run(existing, req)
            return AutomationTriggerResponse(
                automation_run_id=existing.id,
                status=existing.status,
            )

        if req.workflow_name == "workflow_c_lifecycle":
            event_name = "incident.closed" if incident.status == "closed" else "incident.contained"
        else:
            event_name = {
                "workflow_a_triage": "incident.created",
                "workflow_b_approval": "response_action.approved",
            }[req.workflow_name]

        prior_ref = await self.inv_repo.get_latest_external_reference_for_incident(req.incident_id)
        payload: dict[str, Any] = {
            "event": event_name,
            "incident_id": str(req.incident_id),
            "title": incident.title,
            "summary": incident.summary,
            "severity": incident.severity,
            "risk_score": incident.risk_score,
            "status": incident.status,
            "workflow_name": req.workflow_name,
            "response_action_id": str(req.response_action_id) if req.response_action_id else None,
            "idempotency_key": key,
            "external_reference": prior_ref,
        }
        if action is not None:
            payload.update(
                {
                    "decision": action.approval_status,
                    "approved_by": str(action.approved_by) if action.approved_by else None,
                    "approved_at": action.approved_at.isoformat() if action.approved_at else None,
                    "action_type": action.action_type,
                    "action_priority": action.priority,
                    "action_description": action.description,
                    "operational_risk": action.operational_risk,
                    "approval_comment": action.approval_comment,
                }
            )
        if req.workflow_name == "workflow_c_lifecycle":
            payload["closed_at"] = incident.closed_at.isoformat() if incident.closed_at else None

        run = AutomationRun(
            incident_id=req.incident_id,
            response_action_id=req.response_action_id,
            workflow_name=req.workflow_name,
            idempotency_key=key,
            status="triggered",
            request_payload=payload,
            response_payload={},
        )
        session = self.inv_repo.session
        try:
            async with session.begin_nested():
                session.add(run)
                await session.flush()
        except IntegrityError:
            # A concurrent request may have reserved the same key.
            existing = await self.inv_repo.get_automation_by_idempotency_key(key)
            if existing is None:
                raise
            self._validate_existing_run(existing, req)
            return AutomationTriggerResponse(automation_run_id=existing.id, status=existing.status)

        # Persist the triggered record before outbound HTTP so n8n callbacks see it immediately.
        await session.commit()

        n8n_status, n8n_response = await self.n8n.trigger_workflow(req.workflow_name, payload)
        await session.refresh(run)
        if run.status == "triggered":
            run.status = n8n_status
            run.response_payload = n8n_response
            ext_ref = n8n_response.get("external_reference") or n8n_response.get("execution_id")
            if isinstance(ext_ref, (str, int)) and len(str(ext_ref)) <= 255:
                run.external_reference = str(ext_ref)
            if run.status in {"succeeded", "failed"}:
                run.completed_at = _utcnow()
        else:
            # Callback already updated final status/external_reference during the HTTP call.
            run.response_payload = {**n8n_response, **(run.response_payload or {})}

        await session.commit()
        return AutomationTriggerResponse(automation_run_id=run.id, status=run.status)

    async def record_callback(
        self, req: AutomationCallbackRequest, *, ip_address: str | None = None
    ) -> AutomationCallbackResponse:
        """Record or update an automation_runs execution result from an n8n callback."""
        incident = await EventRepository(self.inv_repo.session).get_incident_by_id(req.incident_id)
        if incident is None:
            raise AppError(status_code=404, code="NOT_FOUND", message="Incident not found")

        session = self.inv_repo.session
        existing = await self.inv_repo.get_automation_by_idempotency_key(req.idempotency_key)
        merged_payload = dict(req.response_payload)
        if req.error_message:
            merged_payload["error_message"] = req.error_message
        merged_payload["callback_received"] = True

        if existing is not None:
            if existing.incident_id != req.incident_id or existing.workflow_name != req.workflow_name:
                raise AppError(
                    status_code=409,
                    code="IDEMPOTENCY_CONFLICT",
                    message="The key belongs to another workflow request",
                )
            existing.status = req.status
            if req.external_reference:
                existing.external_reference = req.external_reference
            existing.response_payload = {**(existing.response_payload or {}), **merged_payload}
            if req.status in {"succeeded", "failed"} and existing.completed_at is None:
                existing.completed_at = _utcnow()
            run = existing
        else:
            run = AutomationRun(
                incident_id=req.incident_id,
                workflow_name=req.workflow_name,
                idempotency_key=req.idempotency_key,
                status=req.status,
                external_reference=req.external_reference,
                request_payload={},
                response_payload=merged_payload,
                completed_at=_utcnow() if req.status in {"succeeded", "failed"} else None,
            )
            try:
                async with session.begin_nested():
                    session.add(run)
                    await session.flush()
            except IntegrityError:
                run = await self.inv_repo.get_automation_by_idempotency_key(req.idempotency_key)
                if run is None:
                    raise
                if run.incident_id != req.incident_id or run.workflow_name != req.workflow_name:
                    raise AppError(
                        status_code=409,
                        code="IDEMPOTENCY_CONFLICT",
                        message="The key belongs to another workflow request",
                    )
                run.status = req.status
                if req.external_reference:
                    run.external_reference = req.external_reference
                run.response_payload = {**(run.response_payload or {}), **merged_payload}
                if req.status in {"succeeded", "failed"} and run.completed_at is None:
                    run.completed_at = _utcnow()

        self.inv_repo.add_audit_log(
            actor_id=None,
            action=f"automation.{req.status}",
            resource_type="automation_run",
            resource_id=run.id,
            details={
                "incident_id": str(req.incident_id),
                "workflow_name": req.workflow_name,
                "idempotency_key": req.idempotency_key,
                "external_reference": run.external_reference,
            },
            ip_address=ip_address,
        )
        await session.commit()
        return AutomationCallbackResponse(
            automation_run_id=run.id,
            incident_id=run.incident_id,
            workflow_name=run.workflow_name,
            idempotency_key=run.idempotency_key,
            status=run.status,
            external_reference=run.external_reference,
        )


class InvestigationService:
    """Coordinates investigation lifecycle, SSE stream, approvals, and incident closure."""

    def __init__(self, session) -> None:
        self.session = session
        self.event_repo = EventRepository(session)
        self.inv_repo = InvestigationRepository(session)
        self.automation = AutomationService(self.inv_repo)

    async def trigger_investigation(
        self,
        incident_id: UUID,
        *,
        force_rerun: bool = False,
        actor_id: UUID | None = None,
        ip_address: str | None = None,
    ) -> InvestigateTriggerResponse:
        incident = await self.event_repo.get_incident_by_id(incident_id)
        if incident is None:
            raise AppError(status_code=404, code="NOT_FOUND", message="Incident not found")

        settings = get_settings()
        from ai.agents.llm_backed import llm_configured

        provider_configured = llm_configured(settings)
        deterministic_fallback = (not provider_configured) and bool(settings.enable_dev_fallback)
        if not provider_configured and not settings.enable_dev_fallback:
            raise AppError(
                status_code=503,
                code="LLM_NOT_CONFIGURED",
                message="LLM is not configured on this deployment",
            )

        if incident.status == "closed":
            raise AppError(status_code=409, code="INCIDENT_CLOSED", message="The incident is closed")
        if not force_rerun:
            latest = await self.inv_repo.get_latest_investigation_for_incident(incident_id)
            if latest and latest.status in {"queued", "running"}:
                return InvestigateTriggerResponse(
                    investigation_id=latest.id,
                    status=latest.status,
                    stream_url=f"/api/v1/investigations/{latest.id}/stream",
                )

        inv = Investigation(
            incident_id=incident_id,
            status="queued",
            trigger_type="manual",
            limitations=[],
            evidence_sufficient=False,
        )
        self.session.add(inv)
        await self.session.flush()
        self.inv_repo.add_audit_log(
            actor_id=actor_id,
            action="investigation.started",
            resource_type="investigation",
            resource_id=inv.id,
            details={"incident_id": str(incident_id), "trigger_type": "manual", "force_rerun": force_rerun},
            ip_address=ip_address,
        )
        incident.status = "investigating"
        await self.session.commit()

        return InvestigateTriggerResponse(
            investigation_id=inv.id,
            status=inv.status,
            stream_url=f"/api/v1/investigations/{inv.id}/stream",
            deterministic_fallback=deterministic_fallback,
            message=("Local deterministic summary (no LLM configured)" if deterministic_fallback else None),
        )

    def _next_event_id(self) -> int:
        self._sse_counter = getattr(self, "_sse_counter", 0) + 1
        return self._sse_counter

    async def _replay_checkpoint(
        self, inv: Investigation, last_event_id: int | None
    ) -> AsyncGenerator[str, None]:
        """Replay persisted checkpoint events, skipping anything up to ``last_event_id``."""

        skip = max(0, last_event_id or 0)
        emitted = 0

        def _reserve() -> int | None:
            """Return the next event id to emit, or None when it was already seen."""
            nonlocal emitted
            emitted += 1
            if emitted <= skip:
                return None
            return skip + (emitted - skip) if last_event_id is not None else self._next_event_id()

        started_seq = _reserve()
        if started_seq is not None:
            yield self._sse(
                "investigation_started",
                {"investigation_id": str(inv.id), "mode": "checkpoint_replay"},
                event_id=started_seq,
            )
        for run in await self.inv_repo.list_agent_runs(inv.id):
            event = {"running": "agent_started", "failed": "agent_failed"}.get(run.status, "agent_completed")
            seq = _reserve()
            if seq is None:
                continue
            yield self._sse(
                event,
                {"agent_name": run.agent_name, "step_order": run.step_order},
                event_id=seq,
            )
        event = {
            "failed": "investigation_failed",
            "completed": "investigation_completed",
        }.get(inv.status, "investigation_status")
        seq = _reserve()
        if seq is not None:
            yield self._sse(
                event,
                {"investigation_id": str(inv.id), "status": inv.status},
                event_id=seq,
            )

    async def stream_investigation(
        self,
        investigation_id: UUID,
        *,
        can_start: bool = True,
        last_event_id: int | None = None,
    ) -> AsyncGenerator[str, None]:
        """Execute/stream investigation checkpoints as resumable Server-Sent Events.

        Every event carries a monotonically increasing ``id`` and a ``retry`` hint.
        Clients reconnecting with ``Last-Event-ID`` (or ``?last_event_id=``) only
        receive checkpoint events after that sequence number.
        """
        inv = await self.inv_repo.get_investigation(investigation_id)
        if inv is None:
            raise AppError(status_code=404, code="NOT_FOUND", message="Investigation not found")

        if inv.status != "queued" or not can_start:
            async for message in self._replay_checkpoint(inv, last_event_id):
                yield message
            return

        claimed = await self.session.execute(
            update(Investigation)
            .where(Investigation.id == inv.id, Investigation.status == "queued")
            .values(status="running", started_at=_utcnow())
        )
        if not claimed.rowcount:
            fresh = await self.inv_repo.get_investigation(inv.id)
            async for message in self._replay_checkpoint(fresh, last_event_id):
                yield message
            return
        try:
            await self.session.commit()
            async with aclosing(self._execute_investigation(inv)) as progress:
                async for message in progress:
                    yield message
        finally:
            with CancelScope(shield=True):
                await self.session.rollback()
                stopped = await self.session.execute(
                    update(Investigation)
                    .where(Investigation.id == investigation_id, Investigation.status == "running")
                    .values(
                        status="partial",
                        completed_at=_utcnow(),
                        limitations=["Stream interrupted before completion. Progress checkpoint saved."],
                    )
                )
                if stopped.rowcount:
                    await self.session.execute(
                        update(AgentRun)
                        .where(AgentRun.investigation_id == investigation_id, AgentRun.status == "running")
                        .values(status="failed", completed_at=_utcnow(), error_message="Stream interrupted")
                    )
                await self.session.commit()

    async def _execute_investigation(self, inv: Investigation) -> AsyncGenerator[str, None]:
        settings = get_settings()
        factory = settings.investigation_agent_registry
        if not factory:
            # A configured supported provider enables the five LLM-backed
            # investigation agents. An explicit registry still wins.
            from ai.agents.llm_backed import llm_configured

            if llm_configured(settings):
                factory = "app.integrations.production_agent_registry:build_registry"
        yield self._sse(
            "investigation_started",
            {"investigation_id": str(inv.id), "mode": "langgraph" if factory else "baseline"},
        )
        events = await self.event_repo.get_incident_events(inv.incident_id)
        evidence_records: list[Evidence] = []
        for ev in events:
            rec = Evidence(
                investigation_id=inv.id,
                event_id=ev.id,
                evidence_type="security_event",
                description=f"{ev.rule_description} (rule {ev.rule_id}, level {ev.rule_level})",
                artifact_data={
                    "src_ip": ev.src_ip,
                    "username": ev.username,
                    "event_category": ev.event_category,
                },
            )
            self.session.add(rec)
            evidence_records.append(rec)
        await self.session.flush()

        if factory:
            await self.session.commit()
            async with aclosing(self._stream_langgraph(inv, events, evidence_records, factory)) as progress:
                async for message in progress:
                    yield message
            return

        if evidence_records:
            action = ResponseAction(
                incident_id=inv.incident_id,
                investigation_id=inv.id,
                action_type="investigate_account",
                priority="high",
                description="Review account login history and verify source IP legitimacy.",
                operational_risk="low",
                approval_status="pending",
            )
            self.session.add(action)

        inv.status = "completed"
        inv.evidence_sufficient = False
        inv.limitations = [
            "Baseline review collected telemetry. The LangGraph agents have not assessed evidence sufficiency."
        ]
        inv.executive_summary = (
            f"Baseline evidence collection completed across {len(events)} correlated event(s)."
        )
        inv.completed_at = _utcnow()

        incident = await self.event_repo.get_incident_by_id(inv.incident_id)
        if incident and evidence_records:
            incident.status = "pending_approval"

        await self.session.commit()
        yield self._sse(
            "investigation_completed",
            {"investigation_id": str(inv.id), "status": inv.status},
        )

    async def _stream_langgraph(self, inv, events, evidence, factory: str) -> AsyncGenerator[str, None]:
        from app.integrations.investigation_graph import AGENT_OUTPUTS, load_registry, stream_graph

        investigation_id = inv.id
        runs: dict[str, AgentRun] = {}
        start_times: dict[str, float] = {}
        state: dict = {}
        interrupted = False
        try:
            registry = load_registry(factory)
            async with aclosing(stream_graph(registry, inv, events, evidence)) as graph_progress:
                async for mode, payload in graph_progress:
                    if mode == "values":
                        state = payload
                        continue
                    if mode == "tasks":
                        name = payload.get("name")
                        if name not in AGENT_OUTPUTS or "input" not in payload or name in runs:
                            continue
                        input_summary = {"event_count": len(events), "evidence_count": len(evidence)}
                        if (
                            name == "log_analyst"
                            and factory == "app.integrations.production_agent_registry:build_registry"
                        ):
                            input_summary["soc_references"] = [
                                {"id": item.id, "title": item.title, "url": item.url}
                                for item in retrieve_soc_references(event.event_category for event in events)
                            ]
                        run = AgentRun(
                            investigation_id=investigation_id,
                            agent_name=name,
                            step_order=list(AGENT_OUTPUTS).index(name) + 1,
                            status="running",
                            input_summary=input_summary,
                        )
                        runs[name] = run
                        start_times[name] = monotonic()
                        self.session.add(run)
                        await self.session.commit()
                        yield self._sse("agent_started", {"agent_name": name, "step_order": run.step_order})
                        continue

                    interrupted = interrupted or "__interrupt__" in payload
                    for name, result in payload.items():
                        if name not in runs:
                            continue
                        run = runs[name]
                        output = result.get(AGENT_OUTPUTS[name])
                        run.status = "completed" if output is not None else "failed"
                        run.output_payload = output or {}
                        if output is None:
                            run.error_message = "Agent execution failed. See investigation limitations."
                        run.completed_at = _utcnow()
                        run.duration_ms = int((monotonic() - start_times[name]) * 1000)
                        await self.session.commit()
                        yield self._sse(
                            f"agent_{run.status}", {"agent_name": name, "step_order": run.step_order}
                        )

            pending = await self._save_graph_results(inv, state, interrupted)
            await self.session.commit()
        except Exception:
            logger.error("LangGraph execution failed for investigation %s", investigation_id)
            await self.session.rollback()
            inv = await self.inv_repo.get_investigation(investigation_id)
            inv.status = "failed"
            inv.limitations = ["LangGraph could not complete the investigation."]
            inv.completed_at = _utcnow()
            self.inv_repo.add_audit_log(
                actor_id=None,
                action="investigation.failed",
                resource_type="investigation",
                resource_id=inv.id,
                details={"incident_id": str(inv.incident_id), "reason": "graph_execution_error"},
            )
            incident = await self.event_repo.get_incident_by_id(inv.incident_id)
            if incident and incident.status == "investigating":
                incident.status = "open"
            await self.session.execute(
                update(AgentRun)
                .where(AgentRun.investigation_id == investigation_id, AgentRun.status == "running")
                .values(status="failed", error_message="Graph execution interrupted", completed_at=_utcnow())
            )
            await self.session.commit()
            pending = False

        event = "investigation_completed"
        if pending:
            event = "investigation_waiting_approval"
        elif inv.status == "failed":
            event = "investigation_failed"
        yield self._sse(event, {"investigation_id": str(investigation_id), "status": inv.status})

    async def _save_graph_results(self, inv: Investigation, state: dict, interrupted: bool) -> bool:
        analysis = state.get("incident_analysis") or {}
        recs = (state.get("response_recommendations") or {}).get("recommended_actions", [])
        inv.executive_summary = analysis.get("conclusion")
        inv.evidence_sufficient = bool(analysis.get("evidence_sufficient"))
        inv.limitations = list(
            dict.fromkeys(
                [
                    *analysis.get("limitations", []),
                    *state.get("review_reasons", []),
                    *(f"{item['stage']}: {item['error_type']}" for item in state.get("errors", [])),
                ]
            )
        )
        failed = state.get("execution_status") == "failed"
        inv.status = (
            "failed" if failed else "partial" if interrupted or state.get("needs_review") else "completed"
        )
        inv.completed_at = None if interrupted and recs else _utcnow()
        if failed:
            self.inv_repo.add_audit_log(
                actor_id=None,
                action="investigation.failed",
                resource_type="investigation",
                resource_id=inv.id,
                details={
                    "incident_id": str(inv.incident_id),
                    "reason": "agent_failure",
                    "errors": [f"{e.get('stage')}: {e.get('error_type')}" for e in state.get("errors", [])],
                },
            )

        hypotheses = (state.get("attack_hypotheses") or {}).get("hypotheses", [])
        for hypothesis in hypotheses:
            for technique in hypothesis["techniques"]:
                self.session.add(
                    AttackTechnique(
                        investigation_id=inv.id,
                        tactic=technique["tactic"][:128],
                        technique_id=technique["technique_id"],
                        technique_name=technique["technique_name"][:255],
                        confidence=technique["confidence"],
                        evidence_ids=technique["evidence_ids"],
                        rationale=technique["rationale"],
                    )
                )

        # Agent output is advisory. Only the existing authenticated approval API
        # can make a response decision and trigger the follow-up workflow.
        pending = bool(interrupted and recs and not failed)
        if pending:
            for action in recs:
                self.session.add(
                    ResponseAction(
                        incident_id=inv.incident_id,
                        investigation_id=inv.id,
                        action_type=action["action_type"],
                        priority=action["priority"],
                        description=action["description"],
                        operational_risk=action["operational_risk"],
                        approval_status="pending",
                    )
                )
        incident = await self.event_repo.get_incident_by_id(inv.incident_id)
        if incident and incident.status == "investigating":
            incident.status = "pending_approval" if pending else "open"
        return pending

    def _sse(self, event_name: str, data: dict, *, event_id: int | None = None) -> str:
        seq = event_id if event_id is not None else self._next_event_id()
        return f"id: {seq}\nretry: 3000\nevent: {event_name}\ndata: {json.dumps(data)}\n\n"

    async def get_investigation_detail(self, investigation_id: UUID) -> InvestigationDetailResponse:
        inv = await self.inv_repo.get_investigation(investigation_id)
        if inv is None:
            raise AppError(status_code=404, code="NOT_FOUND", message="Investigation not found")

        runs = await self.inv_repo.list_agent_runs(inv.id)
        ev_list = await self.inv_repo.list_evidence_by_investigation(inv.id)
        techs = await self.inv_repo.list_attack_techniques(inv.id)
        actions = await self.inv_repo.list_response_actions_by_investigation(inv.id)

        return InvestigationDetailResponse(
            id=inv.id,
            incident_id=inv.incident_id,
            status=inv.status,
            trigger_type=inv.trigger_type,
            executive_summary=inv.executive_summary,
            limitations=inv.limitations,
            evidence_sufficient=inv.evidence_sufficient,
            started_at=inv.started_at,
            completed_at=inv.completed_at,
            created_at=inv.created_at,
            agent_runs=runs,
            evidence=ev_list,
            attack_techniques=techs,
            response_actions=actions,
        )

    async def _resume_graph_after_decision(self, inv: Investigation, comment: str) -> None:
        if inv.status != "partial" or inv.completed_at is not None:
            return

        actions = await self.inv_repo.list_response_actions_by_investigation(inv.id)
        if any(action.approval_status == "pending" for action in actions):
            return

        factory = get_settings().investigation_agent_registry
        if not factory:
            raise AppError(status_code=503, code="GRAPH_UNAVAILABLE", message="Agent registry is unavailable")

        approved = [action for action in actions if action.approval_status == "approved"]
        payload = {
            "decision": "approved" if approved else "rejected",
            "approved_by": str(approved[-1].approved_by) if approved else None,
            "approved_actions": sorted(str(action.id) for action in approved),
            "rejection_reason": None if approved else comment,
            "approved_at": _utcnow().isoformat(),
        }
        try:
            from app.integrations.investigation_graph import load_registry, resume_graph

            result = await resume_graph(load_registry(factory), inv.id, payload)
        except Exception:
            logger.error("LangGraph resume failed for investigation %s", inv.id)
            raise AppError(
                status_code=503, code="GRAPH_UNAVAILABLE", message="Investigation could not resume"
            )
        if result is None:
            raise AppError(
                status_code=409,
                code="GRAPH_CHECKPOINT_MISSING",
                message="The approval checkpoint is missing. Start a new investigation.",
            )
        status = result.get("execution_status")
        if status not in {"completed", "partial", "rejected"}:
            raise AppError(
                status_code=503, code="GRAPH_RESUME_FAILED", message="Investigation could not finalize"
            )
        inv.status = "completed" if status == "rejected" else status
        inv.completed_at = _utcnow()
        incident = await self.event_repo.get_incident_by_id(inv.incident_id)
        if incident and incident.status == "pending_approval":
            incident.status = "open"

    async def submit_approval(
        self,
        incident_id: UUID,
        req: ApprovalRequest,
        *,
        actor_id: UUID,
        ip_address: str | None = None,
    ) -> ResponseActionOut:
        action = await self.inv_repo.get_response_action(req.action_id, incident_id, for_update=True)
        if action is None:
            raise AppError(status_code=404, code="NOT_FOUND", message="Response action not found")

        if action.approval_status != "pending":
            raise AppError(
                status_code=409, code="ALREADY_DECIDED", message="The response action already has a decision"
            )

        investigation = await self.inv_repo.get_investigation(action.investigation_id, for_update=True)
        if investigation is None:
            raise AppError(status_code=404, code="NOT_FOUND", message="Investigation not found")

        action.approval_status = req.decision
        action.approved_by = actor_id
        action.approval_comment = req.comment
        action.approved_at = _utcnow()

        self.inv_repo.add_audit_log(
            actor_id=actor_id,
            action=f"response_action.{req.decision}",
            resource_type="response_action",
            resource_id=action.id,
            details={"incident_id": str(incident_id), "comment": req.comment},
            ip_address=ip_address,
        )
        await self.session.flush()
        await self._resume_graph_after_decision(investigation, req.comment)
        await self.session.commit()
        if req.decision == "approved":
            await self.automation.trigger(
                AutomationTriggerRequest(
                    incident_id=incident_id,
                    workflow_name="workflow_b_approval",
                    response_action_id=action.id,
                    idempotency_key=f"approval-{action.id}",
                )
            )

        return ResponseActionOut.model_validate(action)

    async def contain_incident(
        self,
        incident_id: UUID,
        req: ContainIncidentRequest | None,
        *,
        actor_id: UUID,
        ip_address: str | None = None,
    ):
        incident = await self.event_repo.get_incident_by_id(incident_id)
        if incident is None:
            raise AppError(status_code=404, code="NOT_FOUND", message="Incident not found")
        if incident.status == "closed":
            raise AppError(status_code=409, code="INCIDENT_CLOSED", message="The incident is already closed")

        note = req.containment_note if req and req.containment_note else None
        incident.status = "contained"
        if note and not incident.summary:
            incident.summary = note

        self.inv_repo.add_audit_log(
            actor_id=actor_id,
            action="incident.contained",
            resource_type="incident",
            resource_id=incident.id,
            details={"containment_note": note},
            ip_address=ip_address,
        )
        await self.session.commit()

        await self.automation.trigger(
            AutomationTriggerRequest(
                incident_id=incident_id,
                workflow_name="workflow_c_lifecycle",
                idempotency_key=f"contain-{incident.id}",
            )
        )
        return incident

    async def close_incident(
        self,
        incident_id: UUID,
        req: CloseIncidentRequest,
        *,
        actor_id: UUID,
        ip_address: str | None = None,
    ):
        incident = await self.event_repo.get_incident_by_id(incident_id)
        if incident is None:
            raise AppError(status_code=404, code="NOT_FOUND", message="Incident not found")

        incident.status = "closed"
        incident.closed_at = _utcnow()
        incident.summary = req.resolution_note

        self.inv_repo.add_audit_log(
            actor_id=actor_id,
            action="incident.closed",
            resource_type="incident",
            resource_id=incident.id,
            details={"resolution_note": req.resolution_note},
            ip_address=ip_address,
        )
        await self.session.commit()

        await self.automation.trigger(
            AutomationTriggerRequest(
                incident_id=incident_id,
                workflow_name="workflow_c_lifecycle",
                idempotency_key=f"close-{incident.id}",
            )
        )
        return incident

    async def get_timeline(self, incident_id: UUID) -> IncidentTimelineResponse:
        incident = await self.event_repo.get_incident_by_id(incident_id)
        if incident is None:
            raise AppError(status_code=404, code="NOT_FOUND", message="Incident not found")

        entries: list[TimelineEntry] = []

        for ev in await self.event_repo.get_incident_events(incident_id):
            entries.append(
                TimelineEntry(
                    timestamp=_as_utc(ev.occurred_at),
                    entry_type="event",
                    title=ev.rule_description,
                    details={"event_id": str(ev.id), "rule_id": ev.rule_id, "src_ip": ev.src_ip},
                )
            )

        latest_inv = await self.inv_repo.get_latest_investigation_for_incident(incident_id)
        if latest_inv:
            for run in await self.inv_repo.list_agent_runs(latest_inv.id):
                entries.append(
                    TimelineEntry(
                        timestamp=_as_utc(run.started_at),
                        entry_type="agent_run",
                        title=f"Agent {run.agent_name}: {run.status}",
                        details={"step_order": run.step_order, "status": run.status},
                    )
                )

        for action in await self.inv_repo.list_response_actions_by_incident(incident_id):
            if action.approved_at:
                entries.append(
                    TimelineEntry(
                        timestamp=_as_utc(action.approved_at),
                        entry_type="approval",
                        title=f"Action {action.action_type} {action.approval_status}",
                        details={"action_id": str(action.id), "comment": action.approval_comment},
                    )
                )

        runs, _ = await self.inv_repo.list_automation_runs(incident_id=incident_id, limit=100)
        for arun in runs:
            entries.append(
                TimelineEntry(
                    timestamp=_as_utc(arun.triggered_at),
                    entry_type="automation",
                    title=f"Workflow {arun.workflow_name}: {arun.status}",
                    details={"automation_run_id": str(arun.id), "status": arun.status},
                )
            )

        entries.sort(key=lambda item: item.timestamp)
        techniques = await self.inv_repo.list_attack_techniques_by_incident(incident_id)
        from app.schemas.investigations import AttackTechniqueOut

        return IncidentTimelineResponse(
            incident_id=incident_id,
            items=entries,
            attack_techniques=[AttackTechniqueOut.model_validate(t) for t in techniques],
        )

    async def get_dashboard_summary(self) -> DashboardSummaryResponse:
        metrics = await self.inv_repo.get_dashboard_metrics()
        return DashboardSummaryResponse(**metrics)
