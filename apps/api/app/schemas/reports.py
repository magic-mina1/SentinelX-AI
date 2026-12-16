"""Pydantic schemas for reports and SOC report generation."""

from datetime import UTC, datetime, timedelta
from enum import Enum
from typing import Annotated, Any
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints, field_validator, model_validator

REPORT_MAX_RANGE_DAYS = 366
REPORT_MAX_INCIDENTS = 100
REPORT_MAX_SOURCES = 20
SourceName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=64),
]


class ReportLanguage(str, Enum):
    """Supported report languages."""

    en = "en"
    ar = "ar"
    bilingual = "bilingual"


class ReportFormat(str, Enum):
    """Supported downloadable report formats."""

    pdf = "pdf"
    docx = "docx"
    json = "json"


class ReportScope(str, Enum):
    """How much operational detail the report contains."""

    executive = "executive"
    technical = "technical"
    full = "full"


class ReportSeverity(str, Enum):
    """Incident severity filters."""

    low = "low"
    medium = "medium"
    high = "high"
    critical = "critical"


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


class ReportRequest(BaseModel):
    """Filters and rendering options for a SOC report."""

    incident_ids: list[UUID] = Field(default_factory=list, max_length=REPORT_MAX_INCIDENTS)
    start_date: datetime | None = None
    end_date: datetime | None = None
    severities: list[ReportSeverity] = Field(default_factory=list, max_length=4)
    sources: list[SourceName] = Field(default_factory=list, max_length=REPORT_MAX_SOURCES)
    scope: ReportScope = ReportScope.full
    language: ReportLanguage = ReportLanguage.en
    format: ReportFormat = ReportFormat.pdf
    title: str | None = Field(default=None, max_length=120)

    @field_validator("start_date", "end_date")
    @classmethod
    def _normalize_datetime(cls, value: datetime | None) -> datetime | None:
        return _as_utc(value)

    @field_validator("title")
    @classmethod
    def _clean_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = "".join(ch for ch in value if ch.isprintable()).strip()
        return cleaned or None

    @model_validator(mode="after")
    def _validate_range(self) -> "ReportRequest":
        if self.start_date and self.end_date and self.start_date > self.end_date:
            raise ValueError("start_date must be before or equal to end_date")
        effective_end = self.end_date or datetime.now(UTC)
        effective_start = self.start_date
        if effective_start is None and self.end_date is not None:
            effective_start = effective_end - timedelta(days=30)
        if effective_start is not None:
            if effective_end - effective_start > timedelta(days=REPORT_MAX_RANGE_DAYS):
                raise ValueError(f"date range must not exceed {REPORT_MAX_RANGE_DAYS} days")
        return self


class IncidentTrendItem(BaseModel):
    date: str
    count: int


class IncidentTrendResponse(BaseModel):
    trend: list[IncidentTrendItem]


class ThreatSourceItem(BaseModel):
    ip: str
    count: int


class ThreatSourceResponse(BaseModel):
    sources: list[ThreatSourceItem]


class RuleCountItem(BaseModel):
    rule_id: str
    description: str
    count: int


class LogSourceResponse(BaseModel):
    sources: list[str]


class ReportExportResponse(BaseModel):
    report: dict[str, Any]


class ReportSummaryOut(BaseModel):
    incidents: int
    events: int
    critical: int
    high: int
    medium: int
    low: int
    open_incidents: int
    avg_risk_score: float
    log_sources: list[str]
    top_source_ips: list[ThreatSourceItem]
    top_rules: list[RuleCountItem]
    techniques: int
    response_actions: int
    approved_actions: int


class ReportIncidentOut(BaseModel):
    id: UUID
    title: str
    severity: str
    status: str
    risk_score: int
    confidence_score: float
    first_seen_at: datetime
    last_seen_at: datetime
    summary: str | None
    event_count: int
    source_ips: list[str]
    techniques: list[str]
    likely_compromise: bool = False
    compromise_indicators: list[str] = Field(default_factory=list)


class ReportTimelineOut(BaseModel):
    occurred_at: datetime
    rule_id: str
    rule_level: int
    description: str
    source: str
    src_ip: str | None
    username: str | None
    event_category: str | None
    incident_id: UUID | None
    incident_title: str | None


class ReportTechniqueOut(BaseModel):
    incident_id: UUID
    tactic: str
    technique_id: str
    technique_name: str
    confidence: float


class ReportPreviewResponse(BaseModel):
    report_id: UUID
    generated_at: datetime
    title: str
    scope: str
    language: str
    period_start: datetime
    period_end: datetime
    summary: ReportSummaryOut
    incidents: list[ReportIncidentOut]
    timeline: list[ReportTimelineOut]
    techniques: list[ReportTechniqueOut]
    events_truncated: bool
