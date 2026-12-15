"""Immutable report dataset types shared by the PDF and DOCX renderers."""

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

REPORT_CLASSIFICATION = "CONFIDENTIAL — SOC INTERNAL"
REPORT_CLASSIFICATION_AR = "سري — للاستخدام الداخلي"


@dataclass(slots=True)
class ReportEvent:
    event_id: UUID
    occurred_at: datetime
    rule_id: str
    rule_level: int
    description: str
    source: str
    src_ip: str | None
    username: str | None
    event_category: str | None
    incident_id: UUID | None = None
    incident_title: str | None = None


@dataclass(slots=True)
class ReportTechnique:
    incident_id: UUID
    tactic: str
    technique_id: str
    technique_name: str
    confidence: float


@dataclass(slots=True)
class ReportAction:
    incident_id: UUID
    action_type: str
    priority: str
    description: str
    approval_status: str


@dataclass(slots=True)
class ReportIncident:
    id: UUID
    title: str
    severity: str
    status: str
    risk_score: int
    confidence_score: float
    first_seen_at: datetime
    last_seen_at: datetime
    summary: str | None
    event_count: int = 0
    source_ips: list[str] = field(default_factory=list)
    techniques: list[str] = field(default_factory=list)


@dataclass(slots=True)
class ReportSummary:
    incidents: int
    events: int
    critical: int
    high: int
    medium: int
    low: int
    open_incidents: int
    avg_risk_score: float
    log_sources: list[str]
    top_source_ips: list[tuple[str, int]]
    top_rules: list[tuple[str, str, int]]
    techniques: int
    response_actions: int
    approved_actions: int


@dataclass(slots=True)
class ReportDataset:
    report_id: UUID
    generated_at: datetime
    title: str
    scope: str
    language: str
    period_start: datetime
    period_end: datetime
    classification: str
    classification_ar: str
    incidents: list[ReportIncident]
    events: list[ReportEvent]
    techniques: list[ReportTechnique]
    actions: list[ReportAction]
    summary: ReportSummary
    events_truncated: bool = False
