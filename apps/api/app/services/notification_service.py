"""Notification fan-out, channel routing, listing, read-state, and preferences."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models.events import Incident
from app.models.notifications import Notification, NotificationPreference
from app.models.users import User
from app.schemas.notifications import (
    NotificationListResponse,
    NotificationOut,
    NotificationPreferenceOut,
    NotificationPreferenceUpdate,
)

# Severity -> external channel plan (C4). In-app notifications are always stored
# when the user has in_app_enabled/incident_alerts; external providers are not
# configured in this deployment, so delivery channels are planned/recorded only.
SEVERITY_CHANNELS: dict[str, list[str]] = {
    "critical": ["whatsapp", "sms", "email"],
    "high": ["whatsapp", "email"],
    "medium": ["email"],
    "low": ["email"],
    "info": ["email"],
}


def channels_for_severity(severity: str) -> list[str]:
    """Return the ordered external channel plan for a notification severity."""
    return list(SEVERITY_CHANNELS.get((severity or "info").strip().casefold(), ["email"]))


def _utcnow() -> datetime:
    return datetime.now(UTC)


class NotificationService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def fan_out_incident(self, incident: Incident, *, event: str = "incident.created") -> int:
        """Create one in-app notification per active, opted-in user for an incident."""
        users = (
            await self.db.execute(select(User).where(User.is_active.is_(True)))
        ).scalars().all()
        if not users:
            return 0
        prefs = (
            await self.db.execute(select(NotificationPreference))
        ).scalars().all()
        pref_by_user = {pref.user_id: pref for pref in prefs}
        title = f"[{incident.severity.upper()}] {incident.title}"[:255]
        message = (
            incident.summary
            or f"Incident correlated with risk score {incident.risk_score}."
        )
        channels = channels_for_severity(incident.severity)
        created = 0
        for user in users:
            pref = pref_by_user.get(user.id)
            if pref is not None and (not pref.in_app_enabled or not pref.incident_alerts):
                continue
            self.db.add(
                Notification(
                    user_id=user.id,
                    type=event,
                    severity=incident.severity,
                    title=title,
                    message=message,
                    resource_type="incident",
                    resource_id=incident.id,
                    incident_id=incident.id,
                    channels=channels,
                )
            )
            created += 1
        return created

    async def create_notification(
        self,
        user_id: UUID,
        *,
        type: str = "system",
        severity: str = "info",
        title: str,
        message: str = "",
        resource_type: str | None = None,
        resource_id: UUID | None = None,
        incident_id: UUID | None = None,
        channels: list[str] | None = None,
    ) -> NotificationOut:
        row = Notification(
            user_id=user_id,
            type=type,
            severity=severity,
            title=title[:255],
            message=message,
            resource_type=resource_type,
            resource_id=resource_id,
            incident_id=incident_id,
            channels=channels if channels is not None else channels_for_severity(severity),
        )
        self.db.add(row)
        await self.db.commit()
        await self.db.refresh(row)
        return NotificationOut.model_validate(row)

    async def list_for_user(
        self,
        user_id: UUID,
        *,
        unread_only: bool = False,
        limit: int = 50,
        offset: int = 0,
    ) -> NotificationListResponse:
        base = select(Notification).where(Notification.user_id == user_id)
        if unread_only:
            base = base.where(Notification.is_read.is_(False))
        total = (
            await self.db.execute(select(func.count()).select_from(base.subquery()))
        ).scalar_one()
        unread = (
            await self.db.execute(
                select(func.count())
                .select_from(Notification)
                .where(
                    Notification.user_id == user_id,
                    Notification.is_read.is_(False),
                )
            )
        ).scalar_one()
        rows = (
            await self.db.execute(
                base.order_by(Notification.created_at.desc(), Notification.id.desc())
                .offset(offset)
                .limit(limit)
            )
        ).scalars().all()
        return NotificationListResponse(
            items=[NotificationOut.model_validate(row) for row in rows],
            total=int(total),
            unread_count=int(unread),
        )

    async def unread_count(self, user_id: UUID) -> int:
        return int(
            (
                await self.db.execute(
                    select(func.count())
                    .select_from(Notification)
                    .where(
                        Notification.user_id == user_id,
                        Notification.is_read.is_(False),
                    )
                )
            ).scalar_one()
        )

    async def get_for_user(self, notification_id: UUID, user_id: UUID) -> Notification:
        row = (
            await self.db.execute(
                select(Notification).where(
                    Notification.id == notification_id,
                    Notification.user_id == user_id,
                )
            )
        ).scalar_one_or_none()
        if row is None:
            raise AppError(status_code=404, code="NOT_FOUND", message="Notification not found")
        return row

    async def mark_read(
        self, notification_id: UUID, user_id: UUID, *, is_read: bool = True
    ) -> NotificationOut:
        row = await self.get_for_user(notification_id, user_id)
        row.is_read = is_read
        row.read_at = _utcnow() if is_read else None
        await self.db.commit()
        await self.db.refresh(row)
        return NotificationOut.model_validate(row)

    async def mark_all_read(self, user_id: UUID) -> int:
        result = await self.db.execute(
            update(Notification)
            .where(Notification.user_id == user_id, Notification.is_read.is_(False))
            .values(is_read=True, read_at=_utcnow())
        )
        await self.db.commit()
        return int(result.rowcount or 0)

    async def get_preferences(self, user_id: UUID) -> NotificationPreferenceOut:
        pref = (
            await self.db.execute(
                select(NotificationPreference).where(NotificationPreference.user_id == user_id)
            )
        ).scalar_one_or_none()
        if pref is None:
            pref = NotificationPreference(user_id=user_id)
            self.db.add(pref)
            await self.db.commit()
            await self.db.refresh(pref)
        return NotificationPreferenceOut.model_validate(pref)

    async def update_preferences(
        self, user_id: UUID, payload: NotificationPreferenceUpdate
    ) -> NotificationPreferenceOut:
        pref = (
            await self.db.execute(
                select(NotificationPreference).where(NotificationPreference.user_id == user_id)
            )
        ).scalar_one_or_none()
        if pref is None:
            pref = NotificationPreference(user_id=user_id)
            self.db.add(pref)
        for field in ("in_app_enabled", "incident_alerts", "approval_alerts", "report_ready"):
            value = getattr(payload, field)
            if value is not None:
                setattr(pref, field, value)
        pref.updated_at = _utcnow()
        await self.db.commit()
        await self.db.refresh(pref)
        return NotificationPreferenceOut.model_validate(pref)
