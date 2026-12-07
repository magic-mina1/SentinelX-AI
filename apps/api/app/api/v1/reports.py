"""Reports API endpoints for the Reports & Analytics page."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from datetime import datetime, timedelta, timezone

from app.api.v1.auth import CurrentUser, get_current_user
from app.core.database import get_db
from app.models.events import SecurityEvent, Incident
from app.schemas.reports import (
    IncidentTrendResponse,
    ThreatSourceResponse,
    ReportExportResponse,
)

router = APIRouter()

@router.get("/incidents", response_model=IncidentTrendResponse)
async def get_incident_trend(
    days: int = Query(30, ge=1, le=365),
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return incident counts grouped by day for the last N days."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    stmt = (
        select(Incident.created_at, func.count(Incident.id).label('count'))
        .where(Incident.created_at >= cutoff)
        .group_by(Incident.created_at)
        .order_by(Incident.created_at)
    )
    result = await db.execute(stmt)
    rows = result.all()
    
    # تجميع حسب اليوم (في Python عشان نتجنب مشاكل SQLite)
    from collections import defaultdict
    daily_counts = defaultdict(int)
    for row in rows:
        day = row.created_at.strftime('%Y-%m-%d')
        daily_counts[day] += row.count
    
    trend = [{"date": day, "count": count} for day, count in sorted(daily_counts.items())]
    return IncidentTrendResponse(trend=trend)

@router.get("/sources", response_model=ThreatSourceResponse)
async def get_threat_sources(
    limit: int = Query(10, ge=1, le=100),
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return top source IPs by event count."""
    stmt = (
        select(SecurityEvent.src_ip, func.count(SecurityEvent.id).label('count'))
        .where(SecurityEvent.src_ip.isnot(None))
        .group_by(SecurityEvent.src_ip)
        .order_by(func.count(SecurityEvent.id).desc())
        .limit(limit)
    )
    result = await db.execute(stmt)
    rows = result.all()
    return ThreatSourceResponse(
        sources=[{"ip": row.src_ip, "count": row.count} for row in rows]
    )

@router.get("/export", response_model=ReportExportResponse)
async def export_report(
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Export a monthly report (JSON for now)."""
    # نجيب بيانات الشهر
    now = datetime.now(timezone.utc)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    
    # عدد الحوادث
    incidents_stmt = select(func.count(Incident.id)).where(Incident.created_at >= month_start)
    incidents_count = (await db.execute(incidents_stmt)).scalar() or 0
    
    # عدد الأحداث
    events_stmt = select(func.count(SecurityEvent.id)).where(SecurityEvent.occurred_at >= month_start)
    events_count = (await db.execute(events_stmt)).scalar() or 0
    
    return ReportExportResponse(
        report={
            "period": month_start.isoformat(),
            "incidents_count": incidents_count,
            "events_count": events_count,
            "generated_at": now.isoformat(),
        }
    )