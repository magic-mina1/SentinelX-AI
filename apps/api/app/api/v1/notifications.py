"""In-app notification endpoints (list, read state, preferences, test alert)."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.rate_limit import enforce_rate_limit
from app.core.security import CurrentUser, get_current_user
from app.schemas.notifications import (
    NotificationListResponse,
    NotificationOut,
    NotificationPreferenceOut,
    NotificationPreferenceUpdate,
    NotificationReadAllResponse,
    NotificationUpdate,
    TestAlertRequest,
    TestAlertResponse,
)
from app.services.notification_service import NotificationService, channels_for_severity

router = APIRouter()


@router.get("", response_model=NotificationListResponse)
async def list_notifications(
    unread_only: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> NotificationListResponse:
    """List the authenticated user's notifications, newest first."""
    return await NotificationService(db).list_for_user(
        UUID(user.id), unread_only=unread_only, limit=limit, offset=offset
    )


@router.get("/unread-count")
async def get_unread_count(
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, int]:
    """Return the authenticated user's unread notification count."""
    return {"unread_count": await NotificationService(db).unread_count(UUID(user.id))}


@router.get("/preferences", response_model=NotificationPreferenceOut)
async def get_notification_preferences(
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> NotificationPreferenceOut:
    """Read notification preferences, creating defaults on first access."""
    return await NotificationService(db).get_preferences(UUID(user.id))


@router.patch("/preferences", response_model=NotificationPreferenceOut)
async def update_notification_preferences(
    payload: NotificationPreferenceUpdate,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> NotificationPreferenceOut:
    """Update any subset of the authenticated user's notification preferences."""
    return await NotificationService(db).update_preferences(UUID(user.id), payload)


@router.post("/test-alert", response_model=TestAlertResponse)
async def send_test_alert(
    request: Request,
    payload: TestAlertRequest | None = None,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TestAlertResponse:
    """Create a test notification and report the planned external channels."""
    enforce_rate_limit(
        request,
        scope="notifications_test_alert",
        limit=5,
        window_seconds=60,
        key_suffix=user.id,
        settings=settings,
    )
    body = payload or TestAlertRequest()
    service = NotificationService(db)
    channels = channels_for_severity(body.severity)
    notification = await service.create_notification(
        UUID(user.id),
        type="test_alert",
        severity=body.severity,
        title=body.title,
        message=body.message,
        channels=channels,
    )
    return TestAlertResponse(
        status="sent",
        channels=channels,
        notification=notification,
    )


@router.post("/read-all", response_model=NotificationReadAllResponse)
async def mark_all_notifications_read(
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> NotificationReadAllResponse:
    """Mark every unread notification for the authenticated user as read."""
    updated = await NotificationService(db).mark_all_read(UUID(user.id))
    return NotificationReadAllResponse(updated=updated)


@router.patch("/{notification_id}", response_model=NotificationOut)
async def mark_notification_read(
    notification_id: UUID,
    payload: NotificationUpdate,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> NotificationOut:
    """Update read state (defaults to read) for one owned notification."""
    return await NotificationService(db).mark_read(
        notification_id, UUID(user.id), is_read=payload.is_read
    )


@router.post("/{notification_id}/read", response_model=NotificationOut)
async def mark_notification_read_alias(
    notification_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> NotificationOut:
    """Convenience alias marking one owned notification as read."""
    return await NotificationService(db).mark_read(
        notification_id, UUID(user.id), is_read=True
    )
