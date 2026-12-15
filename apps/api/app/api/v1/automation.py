"""Automation endpoints (trigger n8n workflow, callbacks, and list runs)."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import require_roles, resolve_client_ip, verify_n8n_webhook
from app.repositories.investigation_repository import InvestigationRepository
from app.schemas.investigations import (
    AutomationCallbackRequest,
    AutomationCallbackResponse,
    AutomationRunOut,
    AutomationStatusOut,
    AutomationTriggerRequest,
    AutomationTriggerResponse,
    PaginatedAutomationRunsResponse,
)
from app.services.investigation_service import AutomationService

router = APIRouter()


@router.get(
    "/status",
    response_model=AutomationStatusOut,
    dependencies=[Depends(require_roles("admin", "analyst", "viewer"))],
)
async def automation_status() -> AutomationStatusOut:
    """Report whether n8n is configured (webhook base URL set)."""
    base_url = get_settings().n8n_webhook_base_url
    configured = bool(base_url)
    return AutomationStatusOut(
        configured=configured,
        reason=(
            "n8n webhook base URL is configured."
            if configured
            else "n8n not connected — configure N8N_WEBHOOK_BASE_URL."
        ),
    )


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


@router.post(
    "/callback",
    response_model=AutomationCallbackResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_n8n_webhook)],
)
async def automation_callback(
    payload: AutomationCallbackRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> AutomationCallbackResponse:
    """Receive signed execution status callbacks from n8n workflows."""
    service = AutomationService(InvestigationRepository(db))
    return await service.record_callback(
        payload, ip_address=resolve_client_ip(request, get_settings())
    )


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
    idempotency_key: str | None = Query(default=None),
    workflow_name: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> PaginatedAutomationRunsResponse:
    """List automation workflow runs with pagination and filters."""
    repo = InvestigationRepository(db)
    items, total = await repo.list_automation_runs(
        page=page,
        limit=limit,
        incident_id=incident_id,
        status=status_filter,
        idempotency_key=idempotency_key,
        workflow_name=workflow_name,
    )
    return PaginatedAutomationRunsResponse(
        items=[AutomationRunOut.model_validate(item) for item in items],
        total=total,
        page=page,
        limit=limit,
    )
