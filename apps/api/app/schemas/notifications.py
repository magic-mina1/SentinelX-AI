"""Pydantic schemas for in-app notifications and preferences."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    type: str
    severity: str
    title: str
    message: str
    resource_type: str | None = None
    resource_id: UUID | None = None
    incident_id: UUID | None = None
    channels: list[str] = Field(default_factory=list)
    is_read: bool
    read_at: datetime | None = None
    created_at: datetime
    link: str | None = None


class NotificationListResponse(BaseModel):
    items: list[NotificationOut]
    total: int
    unread_count: int


class NotificationUpdate(BaseModel):
    is_read: bool = True


class NotificationReadAllResponse(BaseModel):
    updated: int


class NotificationPreferenceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: UUID
    in_app_enabled: bool
    incident_alerts: bool
    approval_alerts: bool
    report_ready: bool
    updated_at: datetime


class NotificationPreferenceUpdate(BaseModel):
    in_app_enabled: bool | None = None
    incident_alerts: bool | None = None
    approval_alerts: bool | None = None
    report_ready: bool | None = None


class TestAlertRequest(BaseModel):
    severity: str = Field(default="info", pattern="^(info|low|medium|high|critical)$")
    title: str = Field(default="Test notification", min_length=1, max_length=200)
    message: str = Field(
        default="This is a test alert from SentinelX AI notification preferences.",
        min_length=1,
        max_length=1000,
    )


class TestAlertResponse(BaseModel):
    status: str
    channels: list[str]
    notification: NotificationOut
