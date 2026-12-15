"""Incidents endpoints (list, detail, investigate, close, timeline, evidence, approvals)."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.errors import AppError
from app.core.security import CurrentUser, require_roles, resolve_client_ip
from app.repositories.event_repository import EventRepository
from app.repositories.investigation_repository import InvestigationRepository
from app.schemas.events import (
    IncidentDetail,
    IncidentSummary,
    PaginatedIncidentsResponse,
    SecurityEventSummary,
)
from app.schemas.investigations import (
    ApprovalRequest,
    CloseIncidentRequest,
    ContainIncidentRequest,
    EvidenceOut,
    IncidentEvidenceResponse,
    IncidentTimelineResponse,
    InvestigateRequest,
    InvestigateTriggerResponse,
    ResponseActionOut,
)
from app.services.investigation_service import InvestigationService

router = APIRouter()


@router.get(
    "",
    response_model=PaginatedIncidentsResponse,
    dependencies=[Depends(require_roles("admin", "analyst", "viewer"))],
)
async def list_incidents(
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
    status_filter: str | None = Query(default=None, alias="status"),
    severity: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> PaginatedIncidentsResponse:
    """List correlated incidents with pagination and filters."""
    repo = EventRepository(db)
    items, total = await repo.list_incidents(
        page=page,
        limit=limit,
        status=status_filter,
        severity=severity,
    )
    return PaginatedIncidentsResponse(
        items=[IncidentSummary.model_validate(item) for item in items],
        total=total,
        page=page,
        limit=limit,
    )


@router.get(
    "/{incident_id}",
    response_model=IncidentDetail,
    dependencies=[Depends(require_roles("admin", "analyst", "viewer"))],
)
async def get_incident_detail(
    incident_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> IncidentDetail:
    """Fetch incident details along with correlated security events."""
    repo = EventRepository(db)
    incident = await repo.get_incident_by_id(incident_id)
    if incident is None:
        raise AppError(status_code=404, code="NOT_FOUND", message="Incident not found")

    events = await repo.get_incident_events(incident.id)
    latest = await InvestigationRepository(db).get_latest_investigation_for_incident(incident.id)
    summary = IncidentSummary.model_validate(incident)
    return IncidentDetail(
        **summary.model_dump(),
        event_count=len(events),
        latest_investigation_id=latest.id if latest else None,
        events=[SecurityEventSummary.model_validate(ev) for ev in events],
    )


@router.post(
    "/{incident_id}/investigate",
    response_model=InvestigateTriggerResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(require_roles("admin", "analyst"))],
)
async def trigger_investigation(
    incident_id: UUID,
    request: Request,
    payload: InvestigateRequest | None = None,
    db: AsyncSession = Depends(get_db),
    user: CurrentUser = Depends(require_roles("admin", "analyst")),
) -> InvestigateTriggerResponse:
    """Queue a multi-agent investigation for an incident."""
    service = InvestigationService(db)
    force_rerun = payload.force_rerun if payload else False
    return await service.trigger_investigation(
        incident_id,
        force_rerun=force_rerun,
        actor_id=UUID(user.id),
        ip_address=resolve_client_ip(request, get_settings()),
    )


@router.post(
    "/{incident_id}/contain",
    response_model=IncidentSummary,
)
async def contain_incident(
    incident_id: UUID,
    request: Request,
    payload: ContainIncidentRequest | None = None,
    user: CurrentUser = Depends(require_roles("admin", "analyst")),
    db: AsyncSession = Depends(get_db),
) -> IncidentSummary:
    """Transition an incident to contained, log audit trail, and trigger lifecycle automation."""
    service = InvestigationService(db)
    incident = await service.contain_incident(
        incident_id,
        payload,
        actor_id=UUID(user.id),
        ip_address=resolve_client_ip(request, get_settings()),
    )
    return IncidentSummary.model_validate(incident)


@router.post(
    "/{incident_id}/close",
    response_model=IncidentSummary,
)
async def close_incident(
    incident_id: UUID,
    request: Request,
    payload: CloseIncidentRequest,
    user: CurrentUser = Depends(require_roles("admin", "analyst")),
    db: AsyncSession = Depends(get_db),
) -> IncidentSummary:
    """Close an incident with resolution note, audit log, and lifecycle automation."""
    service = InvestigationService(db)
    incident = await service.close_incident(
        incident_id,
        payload,
        actor_id=UUID(user.id),
        ip_address=resolve_client_ip(request, get_settings()),
    )
    return IncidentSummary.model_validate(incident)


@router.get(
    "/{incident_id}/timeline",
    response_model=IncidentTimelineResponse,
    dependencies=[Depends(require_roles("admin", "analyst", "viewer"))],
)
async def get_incident_timeline(
    incident_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> IncidentTimelineResponse:
    """Return chronological timeline of events, agent runs, approvals, and automation."""
    service = InvestigationService(db)
    return await service.get_timeline(incident_id)


@router.get(
    "/{incident_id}/evidence",
    response_model=IncidentEvidenceResponse,
    dependencies=[Depends(require_roles("admin", "analyst", "viewer"))],
)
async def get_incident_evidence(
    incident_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> IncidentEvidenceResponse:
    """Return all evidence records linked to an incident's investigations."""
    event_repo = EventRepository(db)
    if await event_repo.get_incident_by_id(incident_id) is None:
        raise AppError(status_code=404, code="NOT_FOUND", message="Incident not found")

    inv_repo = InvestigationRepository(db)
    records = await inv_repo.list_evidence_by_incident(incident_id)
    return IncidentEvidenceResponse(
        incident_id=incident_id,
        items=[EvidenceOut.model_validate(rec) for rec in records],
    )


@router.post(
    "/{incident_id}/approvals",
    response_model=ResponseActionOut,
)
async def submit_approval(
    incident_id: UUID,
    request: Request,
    payload: ApprovalRequest,
    user: CurrentUser = Depends(require_roles("admin", "analyst")),
    db: AsyncSession = Depends(get_db),
) -> ResponseActionOut:
    """Approve or reject a proposed response action, log audit trail, and trigger n8n if approved."""
    service = InvestigationService(db)
    return await service.submit_approval(
        incident_id,
        payload,
        actor_id=UUID(user.id),
        ip_address=resolve_client_ip(request, get_settings()),
    )
