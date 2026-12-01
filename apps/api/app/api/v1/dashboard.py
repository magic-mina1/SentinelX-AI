"""Dashboard summary endpoint."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import require_roles
from app.schemas.investigations import DashboardSummaryResponse
from app.services.investigation_service import InvestigationService

router = APIRouter()


@router.get(
    "/summary",
    response_model=DashboardSummaryResponse,
    dependencies=[Depends(require_roles("admin", "analyst", "viewer"))],
)
async def get_dashboard_summary(
    db: AsyncSession = Depends(get_db),
) -> DashboardSummaryResponse:
    """Return SOC overview metrics for the dashboard."""
    service = InvestigationService(db)
    return await service.get_dashboard_summary()
