"""Audit log read endpoints (admin only)."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import require_roles
from app.schemas.settings import AuditLogListResponse
from app.services.settings_service import SettingsService

router = APIRouter()


@router.get(
    "",
    response_model=AuditLogListResponse,
    dependencies=[Depends(require_roles("admin"))],
)
async def list_audit_logs(
    action: str | None = Query(default=None, max_length=128),
    resource_type: str | None = Query(default=None, max_length=64),
    actor_id: UUID | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> AuditLogListResponse:
    """Read audit logs with optional filters; restricted to administrators."""
    return await SettingsService(db).list_audit_logs(
        action=action,
        resource_type=resource_type,
        actor_id=actor_id,
        limit=limit,
        offset=offset,
    )
