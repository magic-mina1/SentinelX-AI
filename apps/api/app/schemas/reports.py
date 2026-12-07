"""Pydantic schemas for reports API."""
from pydantic import BaseModel
from typing import List, Dict, Any

class IncidentTrendItem(BaseModel):
    date: str
    count: int

class IncidentTrendResponse(BaseModel):
    trend: List[IncidentTrendItem]

class ThreatSourceItem(BaseModel):
    ip: str
    count: int

class ThreatSourceResponse(BaseModel):
    sources: List[ThreatSourceItem]

class ReportExportResponse(BaseModel):
    report: Dict[str, Any]