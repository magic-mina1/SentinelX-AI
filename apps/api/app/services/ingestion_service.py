"""Security event ingestion service handling normalization, deduplication, and correlation."""

from app.integrations.wazuh_parser import normalize_wazuh_alert
from app.repositories.event_repository import EventRepository
from app.schemas.events import (
    BulkEventsResponse,
    WazuhAlertIngestRequest,
    WazuhAlertIngestResponse,
)
from app.services.correlation_service import CorrelationService


class IngestionService:
    """Coordinates Wazuh alert ingestion, deduplication, persistence, and correlation."""

    def __init__(self, repo: EventRepository) -> None:
        self.repo = repo
        self.correlator = CorrelationService(repo)

    async def ingest_wazuh_alert(
        self, payload: WazuhAlertIngestRequest
    ) -> WazuhAlertIngestResponse:
        normalized = normalize_wazuh_alert(payload)

        existing = await self.repo.get_by_external_id(normalized.external_event_id)
        if existing is not None:
            incident_id = await self.repo.get_incident_id_for_event(existing.id)
            return WazuhAlertIngestResponse(
                event_id=existing.id,
                deduplicated=True,
                incident_id=incident_id,
            )

        event = await self.repo.create_event(normalized)
        incident = await self.correlator.correlate_event(event)
        await self.repo.session.commit()

        return WazuhAlertIngestResponse(
            event_id=event.id,
            deduplicated=False,
            incident_id=incident.id,
        )

    async def ingest_bulk(
        self, payloads: list[WazuhAlertIngestRequest]
    ) -> BulkEventsResponse:
        ingested_count = 0
        deduplicated_count = 0
        incident_ids = []
        seen_incidents = set()

        for item in payloads:
            result = await self.ingest_wazuh_alert(item)
            if result.deduplicated:
                deduplicated_count += 1
            else:
                ingested_count += 1
            if result.incident_id and result.incident_id not in seen_incidents:
                seen_incidents.add(result.incident_id)
                incident_ids.append(result.incident_id)

        return BulkEventsResponse(
            ingested_count=ingested_count,
            deduplicated_count=deduplicated_count,
            incident_ids=incident_ids,
        )
