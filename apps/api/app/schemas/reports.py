"""Pydantic schemas for reports API."""
from typing import Any

from pydantic import BaseModel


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

class ReportExportResponse(BaseModel):
    report: dict[str, Any]