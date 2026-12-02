"""Deterministic event correlation and risk scoring engine."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from app.core.config import get_settings
from app.models.events import Incident, IncidentEvent, SecurityEvent
from app.repositories.event_repository import EventRepository


def _as_utc(dt: datetime) -> datetime:
    """Normalize naive datetimes (e.g. from SQLite) to UTC-aware."""
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def compute_risk_and_severity(events: list[SecurityEvent]) -> tuple[int, str, Decimal]:
    """Deterministically compute risk_score (0-100), severity, and confidence_score."""
    if not events:
        return 0, "low", Decimal("0.000")

    max_level = max(ev.rule_level for ev in events)
    categories = {ev.event_category for ev in events if ev.event_category}

    # Base score from Wazuh rule level (0..16 -> 0..64)
    score = min(64, max_level * 4)

    # Volume bonus (capped at 16)
    score += min(16, max(0, len(events) - 1) * 4)

    # Attack progression bonus: failed auth followed by success or privilege escalation
    if "authentication_failure" in categories and "authentication_success" in categories:
        score += 15
    if "privilege_escalation" in categories:
        score += 10
    if "malware_detection" in categories:
        score += 15

    risk_score = max(0, min(100, score))

    if risk_score >= 85:
        severity = "critical"
    elif risk_score >= 65:
        severity = "high"
    elif risk_score >= 35:
        severity = "medium"
    else:
        severity = "low"

    confidence = min(Decimal("0.950"), Decimal("0.550") + Decimal("0.050") * len(events))
    return risk_score, severity, confidence


def _determine_correlation_rule(event: SecurityEvent, candidate: Incident | None) -> str:
    if candidate is None:
        return "initial_event"
    parts = []
    if event.src_ip:
        parts.append("src_ip")
    if event.agent_id:
        parts.append("agent_id")
    if event.username:
        parts.append("username")
    return "shared_" + "_or_".join(parts) if parts else "time_window"


def _build_incident_title(event: SecurityEvent, event_count: int) -> str:
    target = event.agent_name or event.agent_id or event.dst_ip or "unknown-host"
    actor = f" from {event.src_ip}" if event.src_ip else ""
    if event_count > 1:
        return f"Correlated Security Activity on {target}{actor} ({event_count} events)"
    return f"{event.rule_description} on {target}{actor}"


class CorrelationService:
    """Groups incoming normalized events into Incidents using deterministic rules."""

    def __init__(self, repo: EventRepository) -> None:
        self.repo = repo
        self.window = timedelta(minutes=get_settings().correlation_window_minutes)

    async def correlate_event(self, event: SecurityEvent) -> tuple[Incident, bool]:
        window_start = event.occurred_at - self.window
        candidate = await self.repo.find_candidate_incident(
            window_start=window_start,
            src_ip=event.src_ip,
            agent_id=event.agent_id,
            username=event.username,
        )

        if candidate is None:
            risk_score, severity, confidence = compute_risk_and_severity([event])
            incident = Incident(
                title=_build_incident_title(event, 1),
                summary=event.rule_description,
                status="open",
                severity=severity,
                risk_score=risk_score,
                confidence_score=confidence,
                first_seen_at=event.occurred_at,
                last_seen_at=event.occurred_at,
            )
            self.repo.session.add(incident)
            await self.repo.session.flush()

            link = IncidentEvent(
                incident_id=incident.id,
                event_id=event.id,
                correlation_rule="initial_event",
            )
            self.repo.session.add(link)
            await self.repo.session.flush()
            return incident, True

        rule_name = _determine_correlation_rule(event, candidate)
        link = IncidentEvent(
            incident_id=candidate.id,
            event_id=event.id,
            correlation_rule=rule_name,
        )
        self.repo.session.add(link)
        await self.repo.session.flush()

        events = await self.repo.get_incident_events(candidate.id)
        risk_score, severity, confidence = compute_risk_and_severity(events)
        candidate.risk_score = risk_score
        candidate.severity = severity
        candidate.confidence_score = confidence
        if _as_utc(event.occurred_at) < _as_utc(candidate.first_seen_at):
            candidate.first_seen_at = _as_utc(event.occurred_at)
        if _as_utc(event.occurred_at) > _as_utc(candidate.last_seen_at):
            candidate.last_seen_at = _as_utc(event.occurred_at)
        candidate.title = _build_incident_title(events[0], len(events))
        await self.repo.session.flush()
        return candidate, False
