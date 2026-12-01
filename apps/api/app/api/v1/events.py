"""Security events endpoints (bulk ingest, list, detail)."""

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.errors import AppError
from app.core.security import require_roles
from app.repositories.event_repository import EventRepository
from app.schemas.events import (
    BulkEventsRequest,
    BulkEventsResponse,
    PaginatedEventsResponse,
    SecurityEventDetail,
    SecurityEventSummary,
)
from app.services.ingestion_service import IngestionService

router = APIRouter()


@router.post(
    "/bulk",
    response_model=BulkEventsResponse,
    dependencies=[Depends(require_roles("admin", "analyst"))],
)
async def bulk_ingest_events(
    payload: BulkEventsRequest,
    db: AsyncSession = Depends(get_db),
) -> BulkEventsResponse:
    """Ingest up to 100 security events in a single batch."""
    service = IngestionService(EventRepository(db))
    return await service.ingest_bulk(payload.events)


@router.get(
    "",
    response_model=PaginatedEventsResponse,
    dependencies=[Depends(require_roles("admin", "analyst", "viewer"))],
)
async def list_events(
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
    severity: int | None = Query(default=None, ge=0, le=16),
    src_ip: str | None = Query(default=None),
    agent_id: str | None = Query(default=None),
    rule_id: str | None = Query(default=None),
    from_dt: datetime | None = Query(default=None, alias="from"),
    to_dt: datetime | None = Query(default=None, alias="to"),
    db: AsyncSession = Depends(get_db),
) -> PaginatedEventsResponse:
    """List normalized security events with filtering and pagination."""
    repo = EventRepository(db)
    items, total = await repo.list_events(
        page=page,
        limit=limit,
        severity=severity,
        src_ip=src_ip,
        agent_id=agent_id,
        rule_id=rule_id,
        from_dt=from_dt,
        to_dt=to_dt,
    )
    return PaginatedEventsResponse(
        items=[SecurityEventSummary.model_validate(item) for item in items],
        total=total,
        page=page,
        limit=limit,
    )


@router.get(
    "/{event_id}",
    response_model=SecurityEventDetail,
    dependencies=[Depends(require_roles("admin", "analyst", "viewer"))],
)
async def get_event_detail(
    event_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> SecurityEventDetail:
    """Fetch a single normalized + raw security event by UUID."""
    repo = EventRepository(db)
    event = await repo.get_event_by_id(event_id)
    if event is None:
        raise AppError(status_code=404, code="NOT_FOUND", message="Security event not found")
    return SecurityEventDetail.model_validate(event)
