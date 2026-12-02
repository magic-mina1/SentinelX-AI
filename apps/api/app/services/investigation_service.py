"""Services for investigations, SSE streaming, approvals, closing, automation, and dashboard."""

from collections.abc import AsyncGenerator
from datetime import datetime, timezone
from decimal import Decimal
import json
from uuid import UUID

from sqlalchemy.exc import IntegrityError

from app.core.errors import AppError
from app.integrations.n8n_client import N8nClient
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
    AutomationTriggerRequest,
    AutomationTriggerResponse,
    CloseIncidentRequest,
    DashboardSummaryResponse,
    IncidentTimelineResponse,
    InvestigateTriggerResponse,
    InvestigationDetailResponse,
    ResponseActionOut,
    TimelineEntry,
)

AGENT_SEQUENCE = [
    ("log_analyst", 1),
    ("correlation_agent", 2),
    ("threat_hunter", 3),
    ("incident_analyst", 4),
    ("response_advisor", 5),
]


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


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
        if req.workflow_name == "workflow_b_approval":
            action = (
                await self.inv_repo.get_response_action(req.response_action_id, req.incident_id)
                if req.response_action_id else None
            )
            if action is None or action.approval_status != "approved":
                raise AppError(status_code=409, code="APPROVAL_REQUIRED", message="An approved response action is required")
            key = f"approval-{action.id}"
        elif req.response_action_id is not None:
            raise AppError(status_code=422, code="INVALID_ACTION", message="Only the approval workflow accepts a response action")
        elif req.workflow_name == "workflow_c_lifecycle":
            if incident.status != "closed":
                raise AppError(status_code=409, code="INCIDENT_OPEN", message="The incident must be closed")
            key = f"close-{incident.id}"

        existing = await self.inv_repo.get_automation_by_idempotency_key(key)
        if existing is not None:
            self._validate_existing_run(existing, req)
            return AutomationTriggerResponse(
                automation_run_id=existing.id,
                status=existing.status,
            )

        event_name = {
            "workflow_a_triage": "incident.created",
            "workflow_b_approval": "response_action.approved",
            "workflow_c_lifecycle": "incident.closed",
        }[req.workflow_name]
        payload = {
            "event": event_name,
            "incident_id": str(req.incident_id),
            "title": incident.title,
            "severity": incident.severity,
            "risk_score": incident.risk_score,
            "status": incident.status,
            "workflow_name": req.workflow_name,
            "response_action_id": str(req.response_action_id) if req.response_action_id else None,
            "idempotency_key": key,
        }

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

        run.status, run.response_payload = await self.n8n.trigger_workflow(req.workflow_name, payload)
        execution_id = run.response_payload.get("execution_id")
        if isinstance(execution_id, (str, int)) and len(str(execution_id)) <= 255:
            run.external_reference = str(execution_id)
        if run.status in {"succeeded", "failed"}:
            run.completed_at = _utcnow()
        await session.commit()
        return AutomationTriggerResponse(automation_run_id=run.id, status=run.status)


class InvestigationService:
    """Coordinates investigation lifecycle, SSE stream, approvals, and incident closure."""

    def __init__(self, session) -> None:
        self.session = session
        self.event_repo = EventRepository(session)
        self.inv_repo = InvestigationRepository(session)
        self.automation = AutomationService(self.inv_repo)

    async def trigger_investigation(
        self, incident_id: UUID, *, force_rerun: bool = False
    ) -> InvestigateTriggerResponse:
        incident = await self.event_repo.get_incident_by_id(incident_id)
        if incident is None:
            raise AppError(status_code=404, code="NOT_FOUND", message="Incident not found")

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
        incident.status = "investigating"
        await self.session.commit()

        return InvestigateTriggerResponse(
            investigation_id=inv.id,
            status=inv.status,
            stream_url=f"/api/v1/investigations/{inv.id}/stream",
        )

    async def stream_investigation(
        self, investigation_id: UUID
    ) -> AsyncGenerator[str, None]:
        """Execute/stream investigation checkpoints as Server-Sent Events."""
        inv = await self.inv_repo.get_investigation(investigation_id)
        if inv is None:
            raise AppError(status_code=404, code="NOT_FOUND", message="Investigation not found")

        if inv.status == "completed":
            runs = await self.inv_repo.list_agent_runs(inv.id)
            for run in runs:
                yield self._sse("agent_completed", {"agent_name": run.agent_name, "step_order": run.step_order})
            yield self._sse("investigation_completed", {"investigation_id": str(inv.id), "status": "completed"})
            return

        inv.status = "running"
        inv.started_at = _utcnow()
        await self.session.flush()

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

        for agent_name, step_order in AGENT_SEQUENCE:
            yield self._sse("agent_started", {"agent_name": agent_name, "step_order": step_order})
            run = AgentRun(
                investigation_id=inv.id,
                agent_name=agent_name,
                step_order=step_order,
                status="completed",
                input_summary={"event_count": len(events)},
                output_payload={"evidence_ids": [str(r.id) for r in evidence_records]},
                duration_ms=10,
                completed_at=_utcnow(),
            )
            self.session.add(run)
            await self.session.flush()
            yield self._sse("agent_completed", {"agent_name": agent_name, "step_order": step_order})

        if evidence_records:
            categories = {ev.event_category for ev in events}
            if "authentication_failure" in categories or "authentication_success" in categories:
                tech = AttackTechnique(
                    investigation_id=inv.id,
                    tactic="Credential Access",
                    technique_id="T1110",
                    technique_name="Brute Force",
                    confidence=Decimal("0.850"),
                    evidence_ids=[str(r.id) for r in evidence_records],
                    rationale="Correlated authentication events observed in incident timeline.",
                )
                self.session.add(tech)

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
        inv.evidence_sufficient = len(evidence_records) > 0
        inv.executive_summary = (
            f"Automated baseline investigation completed across {len(events)} correlated event(s)."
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

    @staticmethod
    def _sse(event_name: str, data: dict) -> str:
        return f"event: {event_name}\ndata: {json.dumps(data)}\n\n"

    async def get_investigation_detail(
        self, investigation_id: UUID
    ) -> InvestigationDetailResponse:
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

    async def submit_approval(
        self,
        incident_id: UUID,
        req: ApprovalRequest,
        *,
        actor_id: UUID,
    ) -> ResponseActionOut:
        action = await self.inv_repo.get_response_action(req.action_id, incident_id, for_update=True)
        if action is None:
            raise AppError(status_code=404, code="NOT_FOUND", message="Response action not found")

        if action.approval_status != "pending":
            raise AppError(status_code=409, code="ALREADY_DECIDED", message="The response action already has a decision")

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
        )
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

    async def close_incident(
        self,
        incident_id: UUID,
        req: CloseIncidentRequest,
        *,
        actor_id: UUID,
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
        return IncidentTimelineResponse(incident_id=incident_id, items=entries)

    async def get_dashboard_summary(self) -> DashboardSummaryResponse:
        metrics = await self.inv_repo.get_dashboard_metrics()
        return DashboardSummaryResponse(**metrics)
