"""Persistence and orchestration wrapper for the Anthropic four-agent MAS."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ai.llm_security import sanitize_error_message
from ai.mas.client import AnthropicClient
from ai.mas.pipeline import run_four_agent_pipeline
from app.core.errors import AppError
from app.models.events import Incident
from app.models.mas import MasRun
from app.models.notifications import Notification
from app.repositories.event_repository import EventRepository
from app.schemas.mas import (
    MasRunListResponse,
    MasRunOut,
    MasRunRequest,
    MasRunSummary,
    MasTelemetryEvent,
)
from app.services.notification_service import channels_for_severity


def utcnow() -> datetime:
    return datetime.now(UTC)


def _to_summary(run: MasRun) -> MasRunSummary:
    result = run.result if isinstance(run.result, dict) else {}
    base = MasRunSummary.model_validate(run)
    return base.model_copy(
        update={
            "verdict": result.get("verdict"),
            "severity": result.get("severity"),
        }
    )


def to_out(run: MasRun) -> MasRunOut:
    summary = _to_summary(run)
    return MasRunOut(
        **summary.model_dump(),
        input_events=list(run.input_events or []),
        result=run.result if isinstance(run.result, dict) else None,
    )


class MasService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def _resolve_inputs(
        self, payload: MasRunRequest
    ) -> tuple[list[dict], str, UUID | None]:
        query = payload.query.strip()
        incident_id = payload.incident_id
        if incident_id is not None and payload.events:
            incident = (
                await self.db.execute(select(Incident).where(Incident.id == incident_id))
            ).scalar_one_or_none()
            if incident is None:
                raise AppError(status_code=404, code="NOT_FOUND", message="Incident not found")
            linked = await EventRepository(self.db).get_incident_events(incident_id)
            db_events = [
                {
                    "id": str(row.id),
                    "timestamp": (
                        row.occurred_at.isoformat()
                        if row.occurred_at is not None
                        else None
                    ),
                    "source": row.source,
                    "rule_id": row.rule_id,
                    "rule_level": int(row.rule_level),
                    "description": row.rule_description,
                    "src_ip": row.src_ip,
                    "username": row.username,
                    "event_category": row.event_category,
                    "agent_name": row.agent_name,
                }
                for row in linked
            ]
            events = self._merge_events(db_events, payload.events)
            if not query:
                query = f"Investigate incident: {incident.title}"
            return events, query, incident_id

        if payload.events:
            events = [event.model_dump() for event in payload.events]
            return events, query, incident_id

        if incident_id is not None:
            incident = (
                await self.db.execute(select(Incident).where(Incident.id == incident_id))
            ).scalar_one_or_none()
            if incident is None:
                raise AppError(status_code=404, code="NOT_FOUND", message="Incident not found")
            linked = await EventRepository(self.db).get_incident_events(incident_id)
            events = [
                {
                    "id": str(row.id),
                    "timestamp": (
                        row.occurred_at.isoformat()
                        if row.occurred_at is not None
                        else None
                    ),
                    "source": row.source,
                    "rule_id": row.rule_id,
                    "rule_level": int(row.rule_level),
                    "description": row.rule_description,
                    "src_ip": row.src_ip,
                    "username": row.username,
                    "event_category": row.event_category,
                    "agent_name": row.agent_name,
                }
                for row in linked
            ]
            if not query:
                query = f"Investigate incident: {incident.title}"
            return events, query, incident_id

        if not query:
            raise AppError(
                status_code=422,
                code="VALIDATION_ERROR",
                message="Provide incident_id, telemetry events, or an analyst query",
            )
        return [], query, None

    def _merge_events(
        self, db_events: list[dict], pasted_events: list[MasTelemetryEvent]
    ) -> list[dict]:
        by_id: dict[str, dict] = {}
        for evt in db_events:
            by_id[str(evt["id"])] = evt
        for event in pasted_events:
            by_id.setdefault(event.id, event.model_dump())
        return list(by_id.values())

    async def run(
        self,
        payload: MasRunRequest,
        *,
        actor_id: UUID,
        client: AnthropicClient,
        model: str,
        max_tokens: int = 2048,
    ) -> MasRunOut:
        events, query, incident_id = await self._resolve_inputs(payload)
        selected_model = (payload.model or model).strip()
        run = MasRun(
            user_id=actor_id,
            incident_id=incident_id,
            status="running",
            language=payload.language if payload.language in {"en", "ar"} else "auto",
            model=selected_model,
            query=query,
            input_events=events,
        )
        self.db.add(run)
        await self.db.commit()
        await self.db.refresh(run)

        try:
            result = await run_four_agent_pipeline(
                client,
                model=selected_model,
                query=query,
                events=events,
                language=payload.language,
                max_tokens=max_tokens,
            )
        except Exception as exc:
            run.status = "failed"
            run.error_message = sanitize_error_message(exc, max_length=500)
            run.completed_at = utcnow()
            await self.db.commit()
            raise

        usage = result.get("usage") if isinstance(result.get("usage"), dict) else {}
        run.status = "completed"
        run.language = str(result.get("language") or run.language)
        run.result = result
        run.total_input_tokens = int(usage.get("input_tokens", 0) or 0)
        run.total_output_tokens = int(usage.get("output_tokens", 0) or 0)
        run.error_message = None
        run.completed_at = utcnow()
        self._maybe_notify_likely_compromise(run, result)
        await self.db.commit()
        await self.db.refresh(run)
        return to_out(run)

    def _maybe_notify_likely_compromise(self, run: MasRun, result: dict) -> None:
        """Add a Notification for the run owner on likely compromise or high/critical severity.

        Added to the same session before the final commit so the run update and
        notification are persisted in one transaction.
        """
        if run.user_id is None:
            return
        final = result.get("final") if isinstance(result.get("final"), dict) else {}
        if not final:
            agents = result.get("agents") if isinstance(result.get("agents"), dict) else {}
            candidate = agents.get("lead_soc_commander")
            if isinstance(candidate, dict):
                final = candidate
        verdict = str(result.get("verdict") or final.get("verdict") or "").strip()
        severity_hint = str(result.get("severity") or final.get("severity") or "").strip()
        is_likely_compromise = (
            "compromise" in verdict.lower()
            or severity_hint.lower() in {"critical", "high"}
        )
        if not is_likely_compromise:
            return
        severity = (
            severity_hint.lower()
            if severity_hint.lower() in {"low", "medium", "high", "critical"}
            else "high"
        )
        summary = str(
            final.get("executive_summary")
            or result.get("summary")
            or final.get("summary")
            or ""
        )
        incident_ref = str(run.incident_id) if run.incident_id is not None else "ad-hoc"
        self.db.add(
            Notification(
                user_id=run.user_id,
                type="mas_likely_compromise",
                severity=severity,
                title=f"MAS verdict: {verdict or 'likely_compromise'} ({severity_hint.lower() or 'high'})"[:255],
                message=f"Incident {incident_ref}: {summary[:400]}",
                resource_type="mas_run",
                resource_id=run.id,
                incident_id=run.incident_id,
                channels=channels_for_severity(severity),
            )
        )

    async def list_runs(
        self,
        *,
        user_id: UUID,
        role: str,
        incident_id: UUID | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> MasRunListResponse:
        base = select(MasRun)
        if role == "viewer":
            base = base.where(MasRun.user_id == user_id)
        if incident_id is not None:
            base = base.where(MasRun.incident_id == incident_id)
        total = int(
            (
                await self.db.execute(select(func.count()).select_from(base.subquery()))
            ).scalar_one()
        )
        rows = (
            await self.db.execute(
                base.order_by(MasRun.created_at.desc(), MasRun.id.desc())
                .offset(offset)
                .limit(limit)
            )
        ).scalars().all()
        return MasRunListResponse(
            items=[_to_summary(row) for row in rows],
            total=total,
            limit=limit,
            offset=offset,
        )

    async def get_run(self, run_id: UUID, *, user_id: UUID, role: str) -> MasRunOut:
        run = (
            await self.db.execute(select(MasRun).where(MasRun.id == run_id))
        ).scalar_one_or_none()
        if run is None or (role == "viewer" and run.user_id != user_id):
            raise AppError(status_code=404, code="NOT_FOUND", message="MAS run not found")
        return to_out(run)
