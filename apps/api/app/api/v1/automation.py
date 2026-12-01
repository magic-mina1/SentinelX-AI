"""Automation endpoints (trigger n8n workflow and list runs)."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import require_roles
from app.repositories.investigation_repository import InvestigationRepository
from app.schemas.investigations import (
    AutomationRunOut,
    AutomationTriggerRequest,
    AutomationTriggerResponse,
    PaginatedAutomationRunsResponse,
)
from app.services.investigation_service import AutomationService

router = APIRouter()


@router.post(
    "/trigger",
    response_model=AutomationTriggerResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(require_roles("admin", "analyst"))],
)
async def trigger_automation(
    payload: AutomationTriggerRequest,
    db: AsyncSession = Depends(get_db),
) -> AutomationTriggerResponse:
    """Idempotently trigger an n8n workflow and persist automation_runs."""
    service = AutomationService(InvestigationRepository(db))
    return await service.trigger(payload)


@router.get(
    "/runs",
    response_model=PaginatedAutomationRunsResponse,
    dependencies=[Depends(require_roles("admin", "analyst", "viewer"))],
)
async def list_automation_runs(
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
    incident_id: UUID | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    db: AsyncSession = Depends(get_db),
) -> PaginatedAutomationRunsResponse:
    """List automation workflow runs with pagination and filters."""
    repo = InvestigationRepository(db)
    items, total = await repo.list_automation_runs(
        page=page,
        limit=limit,
        incident_id=incident_id,
        status=status_filter,
    )
    return PaginatedAutomationRunsResponse(
        items=[AutomationRunOut.model_validate(item) for item in items],
        total=total,
        page=page,
        limit=limit,
    )
