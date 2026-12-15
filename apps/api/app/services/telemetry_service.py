"""Live security telemetry status derived from persisted SOC data."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.events import Incident, SecurityEvent
from app.models.investigations import Investigation
from app.schemas.search import TelemetryStatusResponse

OPEN_STATUSES = ("open", "investigating", "pending_approval")


async def _count(db: AsyncSession, stmt) -> int:
    return int((await db.execute(stmt)).scalar_one() or 0)


class TelemetryService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_status(self) -> TelemetryStatusResponse:
        now = datetime.now(UTC)
        minute_ago = now - timedelta(seconds=60)
        hour_ago = now - timedelta(hours=1)
        day_ago = now - timedelta(hours=24)

        minute_count = await _count(
            self.db,
            select(func.count())
            .select_from(SecurityEvent)
            .where(SecurityEvent.occurred_at >= minute_ago),
        )
        hour_count = await _count(
            self.db,
            select(func.count())
            .select_from(SecurityEvent)
            .where(SecurityEvent.occurred_at >= hour_ago),
        )
        day_count = await _count(
            self.db,
            select(func.count())
            .select_from(SecurityEvent)
            .where(SecurityEvent.occurred_at >= day_ago),
        )
        open_incidents = await _count(
            self.db,
            select(func.count())
            .select_from(Incident)
            .where(Incident.status.in_(OPEN_STATUSES)),
        )
        critical_incidents = await _count(
            self.db,
            select(func.count())
            .select_from(Incident)
            .where(
                Incident.status.in_(OPEN_STATUSES),
                Incident.severity == "critical",
            ),
        )
        high_incidents = await _count(
            self.db,
            select(func.count())
            .select_from(Incident)
            .where(
                Incident.status.in_(OPEN_STATUSES),
                Incident.severity == "high",
            ),
        )
        active_investigations = await _count(
            self.db,
            select(func.count())
            .select_from(Investigation)
            .where(Investigation.status.in_(("queued", "running"))),
        )
        last_event_at = (
            await self.db.execute(select(func.max(SecurityEvent.occurred_at)))
        ).scalar_one_or_none()
        if last_event_at is not None and last_event_at.tzinfo is None:
            last_event_at = last_event_at.replace(tzinfo=UTC)

        rate = round(minute_count / 60.0, 2)
        if critical_incidents > 0:
            posture = "critical"
        elif high_incidents > 0:
            posture = "elevated"
        else:
            posture = "secure"

        return TelemetryStatusResponse(
            status=posture,
            posture=posture,
            event_rate=rate,
            events_per_second=rate,
            events_last_minute=minute_count,
            events_last_hour=hour_count,
            events_last_24h=day_count,
            open_incidents=open_incidents,
            critical_incidents=critical_incidents,
            high_incidents=high_incidents,
            active_investigations=active_investigations,
            last_event_at=last_event_at,
            last_updated=now,
            db="connected",
        )
