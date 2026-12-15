"""Investigations endpoints (detail and SSE stream)."""

from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.errors import AppError
from app.core.security import CurrentUser, require_roles
from app.schemas.investigations import InvestigationDetailResponse
from app.services.investigation_service import InvestigationService

router = APIRouter()


@router.get(
    "/{investigation_id}",
    response_model=InvestigationDetailResponse,
    dependencies=[Depends(require_roles("admin", "analyst", "viewer"))],
)
async def get_investigation(
    investigation_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> InvestigationDetailResponse:
    """Fetch full investigation state, agent runs, evidence, techniques, and actions."""
    service = InvestigationService(db)
    return await service.get_investigation_detail(investigation_id)


@router.get(
    "/{investigation_id}/stream",
    dependencies=[Depends(require_roles("admin", "analyst", "viewer"))],
)
async def stream_investigation(
    investigation_id: UUID,
    db: AsyncSession = Depends(get_db),
    user: CurrentUser = Depends(require_roles("admin", "analyst", "viewer")),
    last_event_id_header: str | None = Header(default=None, alias="Last-Event-ID"),
    last_event_id_query: int | None = Query(default=None, alias="last_event_id", ge=0),
) -> StreamingResponse:
    """Stream investigation progress via resumable Server-Sent Events (SSE)."""
    service = InvestigationService(db)
    if await service.inv_repo.get_investigation(investigation_id) is None:
        raise AppError(status_code=404, code="NOT_FOUND", message="Investigation not found")
    last_event_id: int | None = last_event_id_query
    if last_event_id is None and last_event_id_header:
        try:
            last_event_id = max(0, int(last_event_id_header.strip()))
        except ValueError:
            last_event_id = None
    return StreamingResponse(
        service.stream_investigation(
            investigation_id,
            can_start=user.role != "viewer",
            last_event_id=last_event_id,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )
