"""Investigations endpoints (detail and SSE stream)."""

from uuid import UUID

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import require_roles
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
) -> StreamingResponse:
    """Stream investigation progress via Server-Sent Events (SSE)."""
    service = InvestigationService(db)
    return StreamingResponse(
        service.stream_investigation(investigation_id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive"},
    )
