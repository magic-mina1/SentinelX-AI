"""Collect SOC telemetry and build structured incident report datasets."""

from collections import Counter
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.events import Incident, IncidentEvent, SecurityEvent
from app.models.investigations import AttackTechnique, Investigation, ResponseAction
from app.schemas.reports import (
    ReportIncidentOut,
    ReportPreviewResponse,
    ReportRequest,
    ReportSummaryOut,
    ReportTechniqueOut,
    ReportTimelineOut,
    RuleCountItem,
    ThreatSourceItem,
)
from app.services.report_types import (
    REPORT_CLASSIFICATION,
    REPORT_CLASSIFICATION_AR,
    ReportAction,
    ReportDataset,
    ReportEvent,
    ReportIncident,
    ReportSummary,
    ReportTechnique,
    sanitize_optional,
    sanitize_text,
)

DEFAULT_PERIOD_DAYS = 30
MAX_REPORT_EVENTS = 2000
MAX_REPORT_INCIDENTS = 200
PREVIEW_TIMELINE_LIMIT = 20
PREVIEW_TECHNIQUE_LIMIT = 30

TITLE_DEFAULTS = {
    "en": "SentinelX AI — SOC Security Incident Report",
    "ar": "تقرير الحوادث الأمنية",
    "bilingual": "SentinelX AI — SOC Security Incident Report",
}

OPEN_STATUSES = {"open", "investigating", "pending_approval"}
ESCALATION_BONUS = 30
COMPROMISE_CATEGORIES = {
    "authentication_success",
    "privilege_escalation",
    "execution",
    "persistence",
    "exfiltration",
    "lateral_movement",
    "malware",
    "credential_access",
    "command_and_control",
}
COMPROMISE_KEYWORDS = (
    "compromise",
    "malware",
    "ransomware",
    "rootkit",
    "privilege escalation",
    "credential dump",
    "lateral movement",
    "exfiltration",
    "authentication succeeded",
    "successful login",
)
APPROVAL_RANK = {"approved": 0, "pending": 1, "rejected": 2}


def _compromise_indicators(
    incident: Incident,
    linked_events: list[ReportEvent],
    technique_names: list[str],
) -> list[str]:
    del incident, technique_names  # reserved for future signal sources
    """Return deterministic evidence that an incident is likely a compromise."""
    indicators: list[str] = []
    for event in linked_events:
        category = (event.event_category or "").strip().casefold()
        if category in COMPROMISE_CATEGORIES:
            indicators.append(f"event category '{category}'")
        description = (event.description or "").casefold()
        for keyword in COMPROMISE_KEYWORDS:
            if keyword in description:
                indicators.append(f"event description mentions '{keyword}'")
                break
    return list(dict.fromkeys(indicators))


def _as_utc(value: datetime | None) -> datetime:
    if value is None:
        return datetime.now(UTC)
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _severity_rank(severity: str) -> int:
    return {"critical": 0, "high": 1, "medium": 2, "low": 3}.get(severity.casefold(), 4)


class ReportService:
    """Read-only aggregation service used by preview and file generation."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def build(self, request: ReportRequest) -> ReportDataset:
        now = datetime.now(UTC)
        period_end = _as_utc(request.end_date) if request.end_date else now
        period_start = (
            _as_utc(request.start_date)
            if request.start_date
            else period_end - timedelta(days=DEFAULT_PERIOD_DAYS)
        )
        severities = sorted({item.value for item in request.severities})
        sources = sorted({source for source in request.sources if source})
        incident_ids = list(dict.fromkeys(request.incident_ids))

        incidents = await self._load_incidents(
            incident_ids=incident_ids,
            severities=severities,
            sources=sources,
            period_start=period_start,
            period_end=period_end,
        )

        if incident_ids and not request.start_date and not request.end_date and incidents:
            observed_start = min(_as_utc(item.first_seen_at) for item in incidents)
            observed_end = max(_as_utc(item.last_seen_at) for item in incidents)
            period_start = observed_start
            period_end = max(observed_end, observed_start)

        included_ids = [item.id for item in incidents]
        events, event_to_incident = await self._load_events(
            included_ids=included_ids,
            explicit_selection=bool(incident_ids),
            sources=sources,
            period_start=period_start,
            period_end=period_end,
        )
        title_by_id = {item.id: item.title for item in incidents}
        for event in events:
            incident_id = event_to_incident.get(event.event_id)
            event.incident_id = incident_id
            event.incident_title = title_by_id.get(incident_id) if incident_id else None

        techniques = await self._load_techniques(included_ids)
        actions = await self._load_actions(included_ids)

        events_by_incident: dict[UUID, list[ReportEvent]] = {}
        for event in events:
            if event.incident_id is not None:
                events_by_incident.setdefault(event.incident_id, []).append(event)
        techniques_by_incident: dict[UUID, list[str]] = {}
        for technique in techniques:
            techniques_by_incident.setdefault(technique.incident_id, []).append(
                technique.technique_id
            )

        tactics_by_incident: dict[UUID, list[str]] = {}
        for technique in techniques:
            tactics_by_incident.setdefault(technique.incident_id, []).append(technique.tactic)

        report_incidents: list[ReportIncident] = []
        for item in incidents:
            linked_events = events_by_incident.get(item.id, [])
            source_ips = sorted({event.src_ip for event in linked_events if event.src_ip})
            indicators = _compromise_indicators(
                item, linked_events, tactics_by_incident.get(item.id, [])
            )
            likely_compromise = bool(indicators)
            base_risk = int(item.risk_score)
            risk_score = (
                min(100, base_risk + ESCALATION_BONUS) if likely_compromise else base_risk
            )
            report_incidents.append(
                ReportIncident(
                    id=item.id,
                    title=sanitize_text(item.title),
                    severity=item.severity.casefold(),
                    status=item.status,
                    risk_score=risk_score,
                    confidence_score=float(item.confidence_score),
                    first_seen_at=_as_utc(item.first_seen_at),
                    last_seen_at=_as_utc(item.last_seen_at),
                    summary=sanitize_optional(item.summary),
                    event_count=len(linked_events),
                    source_ips=source_ips,
                    techniques=sorted(set(techniques_by_incident.get(item.id, []))),
                    likely_compromise=likely_compromise,
                    compromise_indicators=indicators,
                )
            )
            if likely_compromise and not any(
                action.incident_id == item.id
                and "contain_host" in action.action_type.casefold()
                for action in actions
            ):
                actions.append(
                    ReportAction(
                        incident_id=item.id,
                        action_type="contain_host",
                        priority="critical",
                        description=(
                            "Likely compromise detected: contain the affected host pending "
                            "analyst approval (risk score escalated by +30)."
                        ),
                        approval_status="pending",
                    )
                )
        report_incidents.sort(
            key=lambda item: (_severity_rank(item.severity), -item.risk_score, item.first_seen_at)
        )

        summary = self._build_summary(
            report_incidents, events, techniques, actions, sources
        )
        title = sanitize_text(request.title or TITLE_DEFAULTS[request.language.value])
        return ReportDataset(
            report_id=uuid4(),
            generated_at=now,
            title=title,
            scope=request.scope.value,
            language=request.language.value,
            period_start=period_start,
            period_end=period_end,
            classification=REPORT_CLASSIFICATION,
            classification_ar=REPORT_CLASSIFICATION_AR,
            incidents=report_incidents,
            events=events,
            techniques=techniques,
            actions=actions,
            summary=summary,
            events_truncated=len(events) >= MAX_REPORT_EVENTS,
        )

    async def _load_incidents(
        self,
        *,
        incident_ids: list[UUID],
        severities: list[str],
        sources: list[str],
        period_start: datetime,
        period_end: datetime,
    ) -> list[Incident]:
        stmt = select(Incident)
        if incident_ids:
            stmt = stmt.where(Incident.id.in_(incident_ids))
        else:
            stmt = stmt.where(
                Incident.first_seen_at <= period_end,
                Incident.last_seen_at >= period_start,
            )
        if severities:
            stmt = stmt.where(Incident.severity.in_(severities))
        if sources:
            source_incident_ids = (
                select(IncidentEvent.incident_id)
                .join(SecurityEvent, IncidentEvent.event_id == SecurityEvent.id)
                .where(SecurityEvent.source.in_(sources))
                .distinct()
            )
            stmt = stmt.where(Incident.id.in_(source_incident_ids))
        stmt = stmt.order_by(Incident.risk_score.desc(), Incident.first_seen_at.desc())
        stmt = stmt.limit(MAX_REPORT_INCIDENTS)
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def _load_events(
        self,
        *,
        included_ids: list[UUID],
        explicit_selection: bool,
        sources: list[str],
        period_start: datetime,
        period_end: datetime,
    ) -> tuple[list[ReportEvent], dict[UUID, UUID]]:
        event_to_incident: dict[UUID, UUID] = {}
        event_stmt = select(SecurityEvent)
        if included_ids:
            link_result = await self.db.execute(
                select(IncidentEvent.event_id, IncidentEvent.incident_id).where(
                    IncidentEvent.incident_id.in_(included_ids)
                )
            )
            for event_id, incident_id in link_result.all():
                event_to_incident.setdefault(event_id, incident_id)

        if explicit_selection:
            if not event_to_incident:
                return [], {}
            event_stmt = event_stmt.where(SecurityEvent.id.in_(list(event_to_incident)))
        else:
            event_stmt = event_stmt.where(
                SecurityEvent.occurred_at >= period_start,
                SecurityEvent.occurred_at <= period_end,
            )
        if sources:
            event_stmt = event_stmt.where(SecurityEvent.source.in_(sources))
        event_stmt = event_stmt.order_by(SecurityEvent.occurred_at.desc()).limit(
            MAX_REPORT_EVENTS
        )
        event_result = await self.db.execute(event_stmt)
        events = [
            ReportEvent(
                event_id=row.id,
                occurred_at=_as_utc(row.occurred_at),
                rule_id=sanitize_text(row.rule_id),
                rule_level=int(row.rule_level),
                description=sanitize_text(row.rule_description),
                source=sanitize_text(row.source),
                src_ip=sanitize_optional(row.src_ip),
                username=sanitize_optional(row.username),
                event_category=sanitize_optional(row.event_category),
            )
            for row in event_result.scalars().all()
        ]
        return events, event_to_incident

    async def _load_techniques(self, included_ids: list[UUID]) -> list[ReportTechnique]:
        if not included_ids:
            return []
        stmt = (
            select(AttackTechnique, Investigation.incident_id)
            .join(Investigation, AttackTechnique.investigation_id == Investigation.id)
            .where(Investigation.incident_id.in_(included_ids))
            .order_by(AttackTechnique.confidence.desc())
            .limit(300)
        )
        result = await self.db.execute(stmt)
        deduped: dict[tuple[UUID, str, str], ReportTechnique] = {}
        for technique, incident_id in result.all():
            key = (incident_id, technique.tactic, technique.technique_id)
            candidate = ReportTechnique(
                incident_id=incident_id,
                tactic=sanitize_text(technique.tactic),
                technique_id=sanitize_text(technique.technique_id),
                technique_name=sanitize_text(technique.technique_name),
                confidence=float(technique.confidence),
            )
            existing = deduped.get(key)
            if existing is None or candidate.confidence > existing.confidence:
                deduped[key] = candidate
        return sorted(deduped.values(), key=lambda item: -item.confidence)

    async def _load_actions(self, included_ids: list[UUID]) -> list[ReportAction]:
        if not included_ids:
            return []
        stmt = (
            select(ResponseAction)
            .where(ResponseAction.incident_id.in_(included_ids))
            .order_by(ResponseAction.created_at.desc())
            .limit(300)
        )
        result = await self.db.execute(stmt)
        deduped: dict[tuple, ReportAction] = {}
        for row in result.scalars().all():
            key = (
                row.incident_id,
                (row.action_type or "").strip().casefold(),
                (row.priority or "").strip().casefold(),
                (row.description or "").strip().casefold(),
            )
            candidate = ReportAction(
                incident_id=row.incident_id,
                action_type=sanitize_text(row.action_type),
                priority=sanitize_text(row.priority),
                description=sanitize_text(row.description),
                approval_status=sanitize_text(row.approval_status),
            )
            existing = deduped.get(key)
            if existing is None or APPROVAL_RANK.get(
                candidate.approval_status.casefold(), 3
            ) < APPROVAL_RANK.get(existing.approval_status.casefold(), 3):
                deduped[key] = candidate
        return sorted(
            deduped.values(),
            key=lambda item: (
                APPROVAL_RANK.get(item.approval_status.casefold(), 3),
                item.incident_id,
                item.action_type,
            ),
        )

    @staticmethod
    def _build_summary(
        incidents: list[ReportIncident],
        events: list[ReportEvent],
        techniques: list[ReportTechnique],
        actions: list[ReportAction],
        requested_sources: list[str],
    ) -> ReportSummary:
        severity_counts = Counter(item.severity for item in incidents)
        source_ips = Counter(event.src_ip for event in events if event.src_ip)
        rules = Counter(
            (event.rule_id, event.description) for event in events if event.rule_id
        )
        log_sources = sorted(
            {event.source for event in events if event.source} | set(requested_sources)
        )
        avg_risk = (
            round(sum(item.risk_score for item in incidents) / len(incidents), 1)
            if incidents
            else 0.0
        )
        return ReportSummary(
            incidents=len(incidents),
            events=len(events),
            critical=severity_counts.get("critical", 0),
            high=severity_counts.get("high", 0),
            medium=severity_counts.get("medium", 0),
            low=severity_counts.get("low", 0),
            open_incidents=sum(1 for item in incidents if item.status in OPEN_STATUSES),
            avg_risk_score=avg_risk,
            log_sources=log_sources,
            top_source_ips=source_ips.most_common(5),
            top_rules=[(rule_id, desc, count) for (rule_id, desc), count in rules.most_common(5)],
            techniques=len({item.technique_id for item in techniques}),
            response_actions=len(actions),
            approved_actions=sum(1 for item in actions if item.approval_status == "approved"),
        )

    def to_preview(self, dataset: ReportDataset) -> ReportPreviewResponse:
        timeline = dataset.events[:PREVIEW_TIMELINE_LIMIT]
        return ReportPreviewResponse(
            report_id=dataset.report_id,
            generated_at=dataset.generated_at,
            title=dataset.title,
            scope=dataset.scope,
            language=dataset.language,
            period_start=dataset.period_start,
            period_end=dataset.period_end,
            summary=ReportSummaryOut(
                incidents=dataset.summary.incidents,
                events=dataset.summary.events,
                critical=dataset.summary.critical,
                high=dataset.summary.high,
                medium=dataset.summary.medium,
                low=dataset.summary.low,
                open_incidents=dataset.summary.open_incidents,
                avg_risk_score=dataset.summary.avg_risk_score,
                log_sources=dataset.summary.log_sources,
                top_source_ips=[
                    ThreatSourceItem(ip=ip, count=count)
                    for ip, count in dataset.summary.top_source_ips
                ],
                top_rules=[
                    RuleCountItem(rule_id=rule_id, description=description, count=count)
                    for rule_id, description, count in dataset.summary.top_rules
                ],
                techniques=dataset.summary.techniques,
                response_actions=dataset.summary.response_actions,
                approved_actions=dataset.summary.approved_actions,
            ),
            incidents=[
                ReportIncidentOut(
                    id=item.id,
                    title=item.title,
                    severity=item.severity,
                    status=item.status,
                    risk_score=item.risk_score,
                    confidence_score=item.confidence_score,
                    first_seen_at=item.first_seen_at,
                    last_seen_at=item.last_seen_at,
                    summary=item.summary,
                    event_count=item.event_count,
                    source_ips=item.source_ips,
                    techniques=item.techniques,
                    likely_compromise=item.likely_compromise,
                    compromise_indicators=item.compromise_indicators,
                )
                for item in dataset.incidents
            ],
            timeline=[
                ReportTimelineOut(
                    occurred_at=event.occurred_at,
                    rule_id=event.rule_id,
                    rule_level=event.rule_level,
                    description=event.description,
                    source=event.source,
                    src_ip=event.src_ip,
                    username=event.username,
                    event_category=event.event_category,
                    incident_id=event.incident_id,
                    incident_title=event.incident_title,
                )
                for event in timeline
            ],
            techniques=[
                ReportTechniqueOut(
                    incident_id=item.incident_id,
                    tactic=item.tactic,
                    technique_id=item.technique_id,
                    technique_name=item.technique_name,
                    confidence=item.confidence,
                )
                for item in dataset.techniques[:PREVIEW_TECHNIQUE_LIMIT]
            ],
            events_truncated=len(dataset.events) > PREVIEW_TIMELINE_LIMIT,
        )
