"""Wazuh integration ingestion endpoint."""

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import verify_wazuh_api_key
from app.repositories.event_repository import EventRepository
from app.schemas.events import WazuhAlertIngestRequest, WazuhAlertIngestResponse
from app.services.ingestion_service import IngestionService

router = APIRouter()


@router.post(
    "/wazuh/alerts",
    response_model=WazuhAlertIngestResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_wazuh_api_key)],
)
async def ingest_wazuh_alert(
    payload: WazuhAlertIngestRequest,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> WazuhAlertIngestResponse:
    """Ingest a Wazuh alert, normalize it, deduplicate, and correlate into an incident."""
    service = IngestionService(EventRepository(db))
    result = await service.ingest_wazuh_alert(payload)
    if result.deduplicated:
        response.status_code = status.HTTP_200_OK
    return result
