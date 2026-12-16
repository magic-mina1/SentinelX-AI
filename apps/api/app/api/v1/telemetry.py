"""Live telemetry status endpoint used by the dashboard header."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import require_roles
from app.schemas.search import TelemetryStatusResponse
from app.services.telemetry_service import TelemetryService

router = APIRouter()


@router.get(
    "/status",
    response_model=TelemetryStatusResponse,
    dependencies=[Depends(require_roles("admin", "analyst", "viewer"))],
)
async def telemetry_status(
    db: AsyncSession = Depends(get_db),
) -> TelemetryStatusResponse:
    """Return live posture and event-rate metrics computed from stored telemetry."""
    return await TelemetryService(db).get_status()
