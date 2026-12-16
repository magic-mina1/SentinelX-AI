"""Security event ingestion service handling normalization, deduplication, and correlation."""

from sqlalchemy.exc import IntegrityError

from app.integrations.wazuh_parser import normalize_wazuh_alert
from app.repositories.event_repository import EventRepository
from app.repositories.investigation_repository import InvestigationRepository
from app.schemas.events import (
    BulkEventsResponse,
    WazuhAlertIngestRequest,
    WazuhAlertIngestResponse,
)
from app.schemas.investigations import AutomationTriggerRequest
from app.services.correlation_service import CorrelationService
from app.services.investigation_service import AutomationService
from app.services.notification_service import NotificationService


class IngestionService:
    """Coordinates Wazuh alert ingestion, deduplication, persistence, and correlation."""

    def __init__(self, repo: EventRepository) -> None:
        self.repo = repo
        self.correlator = CorrelationService(repo)
        self.automation = AutomationService(InvestigationRepository(repo.session))

    async def ingest_wazuh_alert(
        self, payload: WazuhAlertIngestRequest
    ) -> WazuhAlertIngestResponse:
        normalized = normalize_wazuh_alert(payload)

        existing = await self.repo.get_by_external_id(normalized.external_event_id)
        if existing is None:
            try:
                event = await self.repo.create_event(normalized)
            except IntegrityError:
                await self.repo.session.rollback()
                existing = await self.repo.get_by_external_id(normalized.external_event_id)
                if existing is None:
                    raise

        if existing is not None:
            incident_id = await self.repo.get_incident_id_for_event(existing.id)
            return WazuhAlertIngestResponse(
                event_id=existing.id,
                deduplicated=True,
                incident_id=incident_id,
            )

        incident, is_new_incident = await self.correlator.correlate_event(event)
        await self.repo.session.commit()

        if is_new_incident:
            notifications = NotificationService(self.repo.session)
            await notifications.fan_out_incident(incident, event="incident.created")
            await self.repo.session.commit()
            await self.automation.trigger(
                AutomationTriggerRequest(
                    incident_id=incident.id,
                    workflow_name="workflow_a_triage",
                    idempotency_key=f"incident-created-{incident.id}",
                )
            )
        elif incident.severity in {"high", "critical"}:
            inv_repo = InvestigationRepository(self.repo.session)
            prior_run = await inv_repo.get_automation_by_idempotency_key(
                f"incident-created-{incident.id}"
            )
            prior_sev = (
                (prior_run.request_payload or {}).get("severity")
                if prior_run is not None
                else None
            )
            if prior_sev not in {"high", "critical"}:
                notifications = NotificationService(self.repo.session)
                await notifications.fan_out_incident(incident, event="incident.escalated")
                await self.repo.session.commit()
                await self.automation.trigger(
                    AutomationTriggerRequest(
                        incident_id=incident.id,
                        workflow_name="workflow_a_triage",
                        idempotency_key=f"incident-escalated-{incident.id}",
                    )
                )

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
