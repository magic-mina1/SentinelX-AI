"""Immutable report dataset types shared by the PDF and DOCX renderers."""

import re
from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

REPORT_CLASSIFICATION = "CONFIDENTIAL — SOC INTERNAL"
REPORT_CLASSIFICATION_AR = "سري — للاستخدام الداخلي"
NOT_AVAILABLE = "[NOT AVAILABLE IN SOURCE DATA]"

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_SCRIPT_BLOCK_RE = re.compile(r"<\s*script\b[^>]*>.*?<\s*/\s*script\s*>", re.IGNORECASE | re.DOTALL)
_HTML_TAG_RE = re.compile(r"</?[A-Za-z][A-Za-z0-9:_-]*(?:\s[^<>]*)?/?>")


def sanitize_text(value: object) -> str:
    """Neutralize script/HTML injection and control characters in report text."""
    if value is None:
        return ""
    text = str(value)
    text = _CONTROL_CHARS_RE.sub("", text)
    text = _SCRIPT_BLOCK_RE.sub("", text)
    text = _HTML_TAG_RE.sub("", text)
    return text.replace("\x00", "")


def sanitize_optional(value: object) -> str | None:
    """Sanitize an optional text value, returning None when empty."""
    if value is None:
        return None
    cleaned = sanitize_text(value)
    return cleaned if cleaned != "" else None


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
    likely_compromise: bool = False
    compromise_indicators: list[str] = field(default_factory=list)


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
