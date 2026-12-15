"""Response actions endpoints (list pending actions, approve/reject one action)."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.errors import AppError
from app.core.security import CurrentUser, require_roles, resolve_client_ip
from app.repositories.investigation_repository import InvestigationRepository
from app.schemas.investigations import (
    PaginatedResponseActionsResponse,
    ResponseActionApproveRequest,
    ResponseActionOut,
)
from app.services.investigation_service import InvestigationService

router = APIRouter()


@router.get("", response_model=PaginatedResponseActionsResponse)
async def list_response_actions(
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
    status_filter: str | None = Query(default=None, alias="status"),
    priority: str | None = Query(default=None),
    user: CurrentUser = Depends(require_roles("admin", "analyst", "viewer")),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponseActionsResponse:
    repo = InvestigationRepository(db)
    items, total = await repo.list_response_actions(
        page=page, limit=limit, status=status_filter, priority=priority
    )
    return PaginatedResponseActionsResponse(
        items=[ResponseActionOut.model_validate(i) for i in items],
        total=total,
        page=page,
        limit=limit,
    )


@router.patch("/{action_id}/approve", response_model=ResponseActionOut)
@router.post("/{action_id}/approve", response_model=ResponseActionOut)
async def approve_response_action(
    action_id: UUID,
    request: Request,
    payload: ResponseActionApproveRequest | None = None,
    user: CurrentUser = Depends(require_roles("admin", "analyst")),
    db: AsyncSession = Depends(get_db),
) -> ResponseActionOut:
    repo = InvestigationRepository(db)
    action = await repo.get_response_action_by_id(action_id, for_update=True)
    if action is None:
        raise AppError(status_code=404, code="NOT_FOUND", message="Response action not found")
    if action.approval_status != "pending":
        raise AppError(
            status_code=409,
            code="ALREADY_DECIDED",
            message="The response action already has a decision",
        )

    from app.schemas.investigations import ApprovalRequest

    comment = (payload.comment if payload else None) or "Approved from Response Center"
    service = InvestigationService(db)
    result = await service.submit_approval(
        action.incident_id,
        ApprovalRequest(action_id=action.id, decision="approved", comment=comment),
        actor_id=UUID(user.id),
        ip_address=resolve_client_ip(request, get_settings()),
    )
    return result


@router.patch("/{action_id}/reject", response_model=ResponseActionOut)
@router.post("/{action_id}/reject", response_model=ResponseActionOut)
async def reject_response_action(
    action_id: UUID,
    request: Request,
    payload: ResponseActionApproveRequest | None = None,
    user: CurrentUser = Depends(require_roles("admin", "analyst")),
    db: AsyncSession = Depends(get_db),
) -> ResponseActionOut:
    repo = InvestigationRepository(db)
    action = await repo.get_response_action_by_id(action_id, for_update=True)
    if action is None:
        raise AppError(status_code=404, code="NOT_FOUND", message="Response action not found")
    if action.approval_status != "pending":
        raise AppError(
            status_code=409,
            code="ALREADY_DECIDED",
            message="The response action already has a decision",
        )

    from app.schemas.investigations import ApprovalRequest

    comment = (payload.comment if payload else None) or "Rejected from Response Center"
    service = InvestigationService(db)
    return await service.submit_approval(
        action.incident_id,
        ApprovalRequest(action_id=action.id, decision="rejected", comment=comment),
        actor_id=UUID(user.id),
        ip_address=resolve_client_ip(request, get_settings()),
    )
