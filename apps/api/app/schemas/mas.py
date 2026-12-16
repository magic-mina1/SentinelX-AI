"""Pydantic schemas for /api/v1/mas endpoints."""

from datetime import UTC, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class MasTelemetryEvent(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str = Field(..., min_length=1, max_length=128)
    timestamp: str | None = Field(default=None, max_length=128)
    source: str | None = Field(default=None, max_length=128)
    rule_id: str | None = Field(default=None, max_length=64)
    rule_level: int | None = Field(default=None, ge=0, le=16)
    description: str = Field(..., min_length=1, max_length=4000)
    src_ip: str | None = Field(default=None, max_length=128)
    username: str | None = Field(default=None, max_length=255)
    event_category: str | None = Field(default=None, max_length=128)


class MasRunRequest(BaseModel):
    incident_id: UUID | None = None
    events: list[MasTelemetryEvent] = Field(default_factory=list, max_length=100)
    query: str = Field(default="", max_length=2000)
    language: Literal["auto", "en", "ar"] = "auto"
    model: str | None = Field(default=None, min_length=1, max_length=128)


class MasRunSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID | None
    incident_id: UUID | None
    status: str
    language: str
    model: str
    query: str
    verdict: str | None = None
    severity: str | None = None
    total_input_tokens: int
    total_output_tokens: int
    error_message: str | None = None
    created_at: datetime
    completed_at: datetime | None = None

    @field_validator("created_at", "completed_at")
    @classmethod
    def ensure_utc(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


class MasRunOut(MasRunSummary):
    input_events: list[dict[str, Any]] = Field(default_factory=list)
    result: dict[str, Any] | None = None


class MasRunListResponse(BaseModel):
    items: list[MasRunSummary]
    total: int
    limit: int
    offset: int


class MasStatusResponse(BaseModel):
    configured: bool
    provider: str = "anthropic"
    model: str
    base_url: str | None = None
    version: str
    max_tokens: int
    live: bool
    available_models: list[str] = Field(default_factory=list)
    fallback_provider: str | None = None
    fallback_model: str | None = None
    fallback_models: list[str] = Field(default_factory=list)
    fallback_configured: bool = False
    fallback_live: bool = False
    agents: list[dict[str, str]]
    error: str | None = None


class MasModelsResponse(BaseModel):
    models: list[dict[str, Any]]
