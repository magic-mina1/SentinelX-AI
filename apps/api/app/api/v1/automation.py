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
async def automation_status(db: AsyncSession = Depends(get_db)) -> AutomationStatusOut:
    """Report n8n configuration and the outcome of the latest 20 runs."""
    base_url = get_settings().n8n_webhook_base_url
    configured = bool(base_url)
    repo = InvestigationRepository(db)
    items, _ = await repo.list_automation_runs(page=1, limit=20)
    total = len(items)
    failed = sum(1 for item in items if item.status == "failed")
    succeeded = sum(1 for item in items if item.status == "succeeded")

    if not configured:
        state = "not_configured"
        reason = "n8n not configured — set N8N_WEBHOOK_BASE_URL."
    elif total == 0:
        state = "configured_no_runs"
        reason = "n8n configured; no runs recorded yet."
    elif failed == total:
        state = "configured_and_failing"
        reason = (
            "n8n configured but all recent runs failed — likely placeholder URL "
            "or wrong webhook path."
        )
    elif succeeded > 0:
        state = "configured_and_succeeding"
        reason = "n8n connected"
    else:
        state = "configured_no_runs"
        reason = "n8n configured; no run has succeeded or failed yet."

    return AutomationStatusOut(
        configured=configured,
        recent_runs_total=total,
        recent_runs_failed=failed,
        recent_runs_succeeded=succeeded,
        state=state,
        reason=reason,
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
    out: list[AutomationRunOut] = []
    for item in items:
        payload = item.response_payload or {}
        raw_status = payload.get("status_code")
        status_code = raw_status if isinstance(raw_status, int) else None
        raw_error = payload.get("error") or payload.get("error_message")
        error_message = raw_error if isinstance(raw_error, str) and raw_error else None
        if item.status == "failed" and error_message is None and status_code is not None:
            error_message = f"Webhook returned HTTP {status_code}"
        out.append(
            AutomationRunOut.model_validate(item).model_copy(
                update={
                    "error_message": error_message,
                    "response_status": status_code,
                }
            )
        )
    return PaginatedAutomationRunsResponse(
        items=out,
        total=total,
        page=page,
        limit=limit,
    )
