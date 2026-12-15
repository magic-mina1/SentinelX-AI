"""Data access repository for investigations, evidence, approvals, automation, and audit logs."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.events import Incident, SecurityEvent
from app.models.investigations import (
    AgentRun,
    AttackTechnique,
    AuditLog,
    AutomationRun,
    Evidence,
    Investigation,
    ResponseAction,
)


class InvestigationRepository:
    """Encapsulates queries for investigations, responses, automation, and dashboard."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_investigation(
        self, investigation_id: UUID, *, for_update: bool = False
    ) -> Investigation | None:
        stmt = select(Investigation).where(Investigation.id == investigation_id)
        if for_update:
            stmt = stmt.with_for_update()
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def get_latest_investigation_for_incident(
        self, incident_id: UUID
    ) -> Investigation | None:
        stmt = (
            select(Investigation)
            .where(Investigation.incident_id == incident_id)
            .order_by(Investigation.created_at.desc())
            .limit(1)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def list_agent_runs(self, investigation_id: UUID) -> list[AgentRun]:
        stmt = (
            select(AgentRun)
            .where(AgentRun.investigation_id == investigation_id)
            .order_by(AgentRun.step_order.asc())
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def list_evidence_by_investigation(self, investigation_id: UUID) -> list[Evidence]:
        stmt = (
            select(Evidence)
            .where(Evidence.investigation_id == investigation_id)
            .order_by(Evidence.created_at.asc())
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def list_evidence_by_incident(self, incident_id: UUID) -> list[Evidence]:
        stmt = (
            select(Evidence)
            .join(Investigation, Investigation.id == Evidence.investigation_id)
            .where(Investigation.incident_id == incident_id)
            .order_by(Evidence.created_at.asc())
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def list_attack_techniques(self, investigation_id: UUID) -> list[AttackTechnique]:
        stmt = (
            select(AttackTechnique)
            .where(AttackTechnique.investigation_id == investigation_id)
            .order_by(AttackTechnique.created_at.asc())
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def list_response_actions_by_investigation(
        self, investigation_id: UUID
    ) -> list[ResponseAction]:
        stmt = (
            select(ResponseAction)
            .where(ResponseAction.investigation_id == investigation_id)
            .order_by(ResponseAction.created_at.asc())
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def list_response_actions_by_incident(
        self, incident_id: UUID
    ) -> list[ResponseAction]:
        stmt = (
            select(ResponseAction)
            .where(ResponseAction.incident_id == incident_id)
            .order_by(ResponseAction.created_at.asc())
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def get_response_action(
        self, action_id: UUID, incident_id: UUID, *, for_update: bool = False
    ) -> ResponseAction | None:
        stmt = select(ResponseAction).where(
            ResponseAction.id == action_id,
            ResponseAction.incident_id == incident_id,
        )
        if for_update:
            stmt = stmt.with_for_update()
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def list_response_actions(
        self,
        *,
        page: int = 1,
        limit: int = 20,
        status: str | None = None,
        priority: str | None = None,
    ) -> tuple[list[ResponseAction], int]:
        filters = []
        if status is not None:
            filters.append(ResponseAction.approval_status == status)
        if priority is not None:
            filters.append(ResponseAction.priority == priority)
        base_stmt = select(ResponseAction)
        count_stmt = select(func.count()).select_from(ResponseAction)
        if filters:
            cond = and_(*filters)
            base_stmt = base_stmt.where(cond)
            count_stmt = count_stmt.where(cond)
        total = int((await self.session.execute(count_stmt)).scalar_one())
        stmt = (
            base_stmt.order_by(ResponseAction.created_at.desc())
            .offset((page - 1) * limit)
            .limit(limit)
        )
        items = list((await self.session.execute(stmt)).scalars().all())
        return items, total

    async def get_response_action_by_id(
        self, action_id: UUID, *, for_update: bool = False
    ) -> ResponseAction | None:
        stmt = select(ResponseAction).where(ResponseAction.id == action_id)
        if for_update:
            stmt = stmt.with_for_update()
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def latest_agent_run(self, agent_name: str) -> AgentRun | None:
        stmt = (
            select(AgentRun)
            .where(AgentRun.agent_name == agent_name)
            .order_by(AgentRun.started_at.desc())
            .limit(1)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def count_agent_runs(self, agent_name: str) -> int:
        stmt = (
            select(func.count())
            .select_from(AgentRun)
            .where(AgentRun.agent_name == agent_name)
        )
        return int((await self.session.execute(stmt)).scalar_one())

    async def list_attack_techniques_by_incident(
        self, incident_id: UUID
    ) -> list[AttackTechnique]:
        stmt = (
            select(AttackTechnique)
            .join(Investigation, Investigation.id == AttackTechnique.investigation_id)
            .where(Investigation.incident_id == incident_id)
            .order_by(AttackTechnique.created_at.asc())
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def get_automation_by_idempotency_key(
        self, idempotency_key: str
    ) -> AutomationRun | None:
        stmt = select(AutomationRun).where(AutomationRun.idempotency_key == idempotency_key)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def get_latest_external_reference_for_incident(
        self, incident_id: UUID
    ) -> str | None:
        stmt = (
            select(AutomationRun.external_reference)
            .where(
                AutomationRun.incident_id == incident_id,
                AutomationRun.external_reference.is_not(None),
            )
            .order_by(AutomationRun.triggered_at.desc())
            .limit(1)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def list_automation_runs(
        self,
        *,
        page: int = 1,
        limit: int = 20,
        incident_id: UUID | None = None,
        status: str | None = None,
        idempotency_key: str | None = None,
        workflow_name: str | None = None,
    ) -> tuple[list[AutomationRun], int]:
        filters = []
        if incident_id is not None:
            filters.append(AutomationRun.incident_id == incident_id)
        if status is not None:
            filters.append(AutomationRun.status == status)
        if idempotency_key is not None:
            filters.append(AutomationRun.idempotency_key == idempotency_key)
        if workflow_name is not None:
            filters.append(AutomationRun.workflow_name == workflow_name)

        base_stmt = select(AutomationRun)
        count_stmt = select(func.count()).select_from(AutomationRun)
        if filters:
            cond = and_(*filters)
            base_stmt = base_stmt.where(cond)
            count_stmt = count_stmt.where(cond)

        total = int((await self.session.execute(count_stmt)).scalar_one())
        stmt = (
            base_stmt.order_by(AutomationRun.triggered_at.desc())
            .offset((page - 1) * limit)
            .limit(limit)
        )
        items = list((await self.session.execute(stmt)).scalars().all())
        return items, total

    async def get_dashboard_metrics(self) -> dict:
        open_incidents = int(
            (
                await self.session.execute(
                    select(func.count())
                    .select_from(Incident)
                    .where(Incident.status != "closed")
                )
            ).scalar_one()
        )
        critical_count = int(
            (
                await self.session.execute(
                    select(func.count())
                    .select_from(Incident)
                    .where(Incident.status != "closed", Incident.severity == "critical")
                )
            ).scalar_one()
        )
        cutoff = datetime.now(UTC) - timedelta(hours=24)
        events_24h = int(
            (
                await self.session.execute(
                    select(func.count())
                    .select_from(SecurityEvent)
                    .where(SecurityEvent.occurred_at >= cutoff)
                )
            ).scalar_one()
        )
        pending_approvals = int(
            (
                await self.session.execute(
                    select(func.count())
                    .select_from(ResponseAction)
                    .where(ResponseAction.approval_status == "pending")
                )
            ).scalar_one()
        )

        sev_rows = (
            await self.session.execute(
                select(Incident.severity, func.count()).group_by(Incident.severity)
            )
        ).all()
        severity_distribution = {"low": 0, "medium": 0, "high": 0, "critical": 0}
        for sev, cnt in sev_rows:
            severity_distribution[str(sev)] = int(cnt)

        tactic_rows = (
            await self.session.execute(
                select(AttackTechnique.tactic, func.count())
                .group_by(AttackTechnique.tactic)
                .order_by(func.count().desc())
                .limit(5)
            )
        ).all()
        mitre_top_tactics = [
            {"tactic": str(tactic), "count": int(cnt)} for tactic, cnt in tactic_rows
        ]

        return {
            "open_incidents": open_incidents,
            "critical_count": critical_count,
            "events_24h": events_24h,
            "pending_approvals": pending_approvals,
            "mitre_top_tactics": mitre_top_tactics,
            "severity_distribution": severity_distribution,
        }

    def add_audit_log(
        self,
        *,
        actor_id: UUID | None,
        action: str,
        resource_type: str,
        resource_id: UUID | None,
        details: dict,
        ip_address: str | None = None,
    ) -> AuditLog:
        log = AuditLog(
            actor_id=actor_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            details=details,
            ip_address=ip_address,
        )
        self.session.add(log)
        return log
