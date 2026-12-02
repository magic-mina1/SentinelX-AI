"""Pydantic v2 contracts for Wazuh alert ingestion, normalized events, and incidents."""

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class EventCategory(str, Enum):
    """Approved event categories (never free-form LLM text)."""

    AUTHENTICATION_FAILURE = "authentication_failure"
    AUTHENTICATION_SUCCESS = "authentication_success"
    PRIVILEGE_ESCALATION = "privilege_escalation"
    PROCESS_EXECUTION = "process_execution"
    NETWORK_CONNECTION = "network_connection"
    FILE_MODIFICATION = "file_modification"
    MALWARE_DETECTION = "malware_detection"
    POLICY_VIOLATION = "policy_violation"
    OTHER = "other"


class WazuhRulePayload(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str = Field(..., min_length=1, max_length=64)
    level: int = Field(..., ge=0, le=16)
    description: str = Field(..., min_length=1)
    groups: list[str] = Field(default_factory=list)
    mitre: dict[str, Any] | None = None


class WazuhAgentPayload(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str | None = Field(default=None, max_length=64)
    name: str | None = Field(default=None, max_length=255)
    ip: str | None = Field(default=None, max_length=64)


class WazuhAlertIngestRequest(BaseModel):
    """Payload accepted by POST /api/v1/integrations/wazuh/alerts."""

    model_config = ConfigDict(extra="allow")

    external_event_id: str | None = Field(default=None, min_length=1, max_length=255)
    id: str | None = Field(default=None, min_length=1, max_length=255)
    timestamp: datetime
    source: Literal["wazuh"] = "wazuh"
    rule: WazuhRulePayload
    agent: WazuhAgentPayload | None = None
    data: dict[str, Any] = Field(default_factory=dict)
    full_log: str | None = None
    raw_payload: dict[str, Any] | None = None

    @field_validator("timestamp")
    @classmethod
    def ensure_utc_timestamp(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)


class WazuhAlertIngestResponse(BaseModel):
    event_id: UUID
    deduplicated: bool
    incident_id: UUID | None = None


class BulkEventsRequest(BaseModel):
    events: list[WazuhAlertIngestRequest] = Field(..., min_length=1, max_length=100)


class BulkEventsResponse(BaseModel):
    ingested_count: int
    deduplicated_count: int
    incident_ids: list[UUID]


class SecurityEventSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    external_event_id: str
    source: str
    agent_id: str | None
    agent_name: str | None
    rule_id: str
    rule_level: int
    rule_description: str
    src_ip: str | None
    dst_ip: str | None
    username: str | None
    event_category: str | None
    occurred_at: datetime
    ingested_at: datetime

    @field_validator("occurred_at", "ingested_at")
    @classmethod
    def serialize_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)


class SecurityEventDetail(SecurityEventSummary):
    normalized_payload: dict[str, Any]
    raw_payload: dict[str, Any]

    @model_validator(mode="after")
    def include_raw_telemetry(self) -> "SecurityEventDetail":
        self.normalized_payload = {**self.normalized_payload, "raw_payload": self.raw_payload}
        return self


class PaginatedEventsResponse(BaseModel):
    items: list[SecurityEventSummary]
    total: int
    page: int
    limit: int


class IncidentSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    summary: str | None
    status: str
    severity: str
    risk_score: int
    confidence_score: float
    first_seen_at: datetime
    last_seen_at: datetime
    closed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime

    @field_validator("first_seen_at", "last_seen_at", "closed_at", "created_at", "updated_at")
    @classmethod
    def serialize_utc(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)


class PaginatedIncidentsResponse(BaseModel):
    items: list[IncidentSummary]
    total: int
    page: int
    limit: int


class IncidentDetail(IncidentSummary):
    latest_investigation_id: UUID | None = None
    event_count: int
    events: list[SecurityEventSummary] = Field(default_factory=list)


class HealthResponse(BaseModel):
    status: str
    db: str
    version: str
