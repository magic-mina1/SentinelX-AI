"""Reports API endpoints for the Reports & Analytics page."""
import json
from dataclasses import asdict
from datetime import UTC, datetime, timedelta

from fastapi.encoders import jsonable_encoder
from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.auth import CurrentUser, get_current_user
from app.core.database import get_db
from app.models.events import Incident, SecurityEvent
from app.schemas.reports import (
    IncidentTrendResponse,
    LogSourceResponse,
    ReportExportResponse,
    ReportFormat,
    ReportPreviewResponse,
    ReportRequest,
    ThreatSourceResponse,
)
from app.services.report_docx import render_docx
from app.services.report_pdf import render_pdf
from app.services.report_service import ReportService

router = APIRouter()

_DOCX_MEDIA_TYPE = (
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
)


def _download_filename(report_id, generated_at: datetime, fmt: ReportFormat) -> str:
    stamp = generated_at.strftime("%Y%m%d")
    short_id = str(report_id)[:8].upper()
    return f"SentinelX-SOC-Report-{stamp}-{short_id}.{fmt.value}"

@router.get("/incidents", response_model=IncidentTrendResponse)
async def get_incident_trend(
    days: int = Query(30, ge=1, le=365),
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return incident counts grouped by day for the last N days."""
    cutoff = datetime.now(UTC) - timedelta(days=days)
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
    now = datetime.now(UTC)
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


@router.get("/log-sources", response_model=LogSourceResponse)
async def list_log_sources(
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return the log sources available for filtering SOC reports."""
    stmt = (
        select(SecurityEvent.source)
        .where(SecurityEvent.source.isnot(None))
        .distinct()
        .order_by(SecurityEvent.source)
    )
    result = await db.execute(stmt)
    return LogSourceResponse(sources=[row[0] for row in result.all() if row[0]])


@router.post("/preview", response_model=ReportPreviewResponse)
async def preview_report(
    payload: ReportRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Build a read-only preview of the report that would be generated."""
    service = ReportService(db)
    dataset = await service.build(payload)
    return service.to_preview(dataset)


@router.post(
    "/generate",
    response_class=Response,
    responses={
        200: {
            "content": {
                "application/pdf": {},
                _DOCX_MEDIA_TYPE: {},
                "application/json": {},
            },
            "description": "Downloadable SOC report as PDF, DOCX, or JSON.",
        }
    },
)
async def generate_report(
    payload: ReportRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Generate and download a SOC report as PDF, DOCX, or JSON."""
    service = ReportService(db)
    dataset = await service.build(payload)
    if payload.format is ReportFormat.docx:
        content = render_docx(dataset)
        media_type = _DOCX_MEDIA_TYPE
    elif payload.format is ReportFormat.json:
        content = json.dumps(
            jsonable_encoder(asdict(dataset)), ensure_ascii=False, indent=2
        ).encode("utf-8")
        media_type = "application/json"
    else:
        content = render_pdf(dataset)
        media_type = "application/pdf"
    filename = _download_filename(dataset.report_id, dataset.generated_at, payload.format)
    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
            "X-Report-Id": str(dataset.report_id),
        },
    )
