"""Pydantic schemas for global search and telemetry status."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class SearchIncidentHit(BaseModel):
    id: UUID
    title: str
    summary: str | None = None
    severity: str
    status: str
    risk_score: int
    url: str


class SearchEventHit(BaseModel):
    id: UUID
    rule_id: str
    description: str
    src_ip: str | None = None
    username: str | None = None
    occurred_at: datetime
    url: str


class SearchInvestigationHit(BaseModel):
    id: UUID
    incident_id: UUID
    status: str
    executive_summary: str | None = None
    url: str


class SearchTechniqueHit(BaseModel):
    id: UUID
    investigation_id: UUID
    incident_id: UUID | None = None
    technique_id: str
    technique_name: str
    tactic: str
    url: str


class SearchResultItem(BaseModel):
    type: str
    id: str
    title: str
    subtitle: str = ""
    url: str
    link: str = ""
    severity: str | None = None
    status: str | None = None
    timestamp: datetime | None = None


class SearchResponse(BaseModel):
    query: str
    total: int
    incidents: list[SearchIncidentHit] = Field(default_factory=list)
    events: list[SearchEventHit] = Field(default_factory=list)
    investigations: list[SearchInvestigationHit] = Field(default_factory=list)
    techniques: list[SearchTechniqueHit] = Field(default_factory=list)
    results: list[SearchResultItem] = Field(default_factory=list)


class TelemetryStatusResponse(BaseModel):
    status: str
    posture: str
    event_rate: float
    events_per_second: float
    events_last_minute: int
    events_last_hour: int
    events_last_24h: int
    open_incidents: int
    critical_incidents: int
    high_incidents: int
    active_investigations: int
    last_event_at: datetime | None = None
    last_updated: datetime
    db: str = "connected"
