"""Cross-entity global search service."""

from datetime import UTC, datetime

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.events import Incident, SecurityEvent
from app.models.investigations import AttackTechnique, Investigation
from app.schemas.search import (
    SearchEventHit,
    SearchIncidentHit,
    SearchInvestigationHit,
    SearchResponse,
    SearchResultItem,
    SearchTechniqueHit,
)


def _utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _like(query: str) -> str:
    escaped = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


class SearchService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def search(self, query: str, *, limit: int = 5) -> SearchResponse:
        q = (query or "").strip()
        if not q:
            return SearchResponse(query="", total=0)
        pattern = _like(q)

        incidents = (
            (
                await self.db.execute(
                    select(Incident)
                    .where(
                        or_(
                            Incident.title.ilike(pattern, escape="\\"),
                            Incident.summary.ilike(pattern, escape="\\"),
                        )
                    )
                    .order_by(Incident.updated_at.desc())
                    .limit(limit)
                )
            )
            .scalars()
            .all()
        )

        events = (
            (
                await self.db.execute(
                    select(SecurityEvent)
                    .where(
                        or_(
                            SecurityEvent.rule_description.ilike(pattern, escape="\\"),
                            SecurityEvent.rule_id.ilike(pattern, escape="\\"),
                            SecurityEvent.src_ip.ilike(pattern, escape="\\"),
                            SecurityEvent.username.ilike(pattern, escape="\\"),
                            SecurityEvent.agent_name.ilike(pattern, escape="\\"),
                            SecurityEvent.external_event_id.ilike(pattern, escape="\\"),
                        )
                    )
                    .order_by(SecurityEvent.occurred_at.desc())
                    .limit(limit)
                )
            )
            .scalars()
            .all()
        )

        investigations = (
            (
                await self.db.execute(
                    select(Investigation)
                    .where(
                        or_(
                            Investigation.executive_summary.ilike(pattern, escape="\\"),
                            Investigation.status.ilike(pattern, escape="\\"),
                        )
                    )
                    .order_by(Investigation.created_at.desc())
                    .limit(limit)
                )
            )
            .scalars()
            .all()
        )

        techniques_rows = (
            await self.db.execute(
                select(AttackTechnique, Investigation.incident_id)
                .join(Investigation, Investigation.id == AttackTechnique.investigation_id)
                .where(
                    or_(
                        AttackTechnique.technique_id.ilike(pattern, escape="\\"),
                        AttackTechnique.technique_name.ilike(pattern, escape="\\"),
                        AttackTechnique.tactic.ilike(pattern, escape="\\"),
                    )
                )
                .order_by(AttackTechnique.created_at.desc())
                .limit(limit)
            )
        ).all()

        incident_hits = [
            SearchIncidentHit(
                id=row.id,
                title=row.title,
                summary=row.summary,
                severity=row.severity,
                status=row.status,
                risk_score=int(row.risk_score),
                url=f"/incident-center?incident={row.id}",
            )
            for row in incidents
        ]
        event_hits = [
            SearchEventHit(
                id=row.id,
                rule_id=row.rule_id,
                description=row.rule_description,
                src_ip=row.src_ip,
                username=row.username,
                occurred_at=_utc(row.occurred_at) or datetime.now(UTC),
                url=f"/live-events?event={row.id}",
            )
            for row in events
        ]
        investigation_hits = [
            SearchInvestigationHit(
                id=row.id,
                incident_id=row.incident_id,
                status=row.status,
                executive_summary=row.executive_summary,
                url=f"/investigation-room?investigation={row.id}",
            )
            for row in investigations
        ]
        technique_hits = [
            SearchTechniqueHit(
                id=technique.id,
                investigation_id=technique.investigation_id,
                incident_id=incident_id,
                technique_id=technique.technique_id,
                technique_name=technique.technique_name,
                tactic=technique.tactic,
                url=(
                    f"/attack-timeline?technique={technique.technique_id}"
                    + (f"&incident={incident_id}" if incident_id else "")
                ),
            )
            for technique, incident_id in techniques_rows
        ]

        flat: list[SearchResultItem] = []
        for hit in incident_hits:
            flat.append(
                SearchResultItem(
                    type="incident",
                    id=str(hit.id),
                    title=hit.title,
                    subtitle=f"{hit.severity} · {hit.status} · risk {hit.risk_score}",
                    url=hit.url,
                    link=hit.url,
                    severity=hit.severity,
                    status=hit.status,
                )
            )
        for hit in event_hits:
            flat.append(
                SearchResultItem(
                    type="event",
                    id=str(hit.id),
                    title=hit.description,
                    subtitle=" · ".join(
                        part for part in (f"rule {hit.rule_id}", hit.src_ip or "", hit.username or "") if part
                    ),
                    url=hit.url,
                    link=hit.url,
                    timestamp=hit.occurred_at,
                )
            )
        for hit in investigation_hits:
            flat.append(
                SearchResultItem(
                    type="investigation",
                    id=str(hit.id),
                    title=hit.executive_summary or f"Investigation {str(hit.id)[:8]}",
                    subtitle=hit.status,
                    url=hit.url,
                    link=hit.url,
                    status=hit.status,
                )
            )
        for hit in technique_hits:
            flat.append(
                SearchResultItem(
                    type="technique",
                    id=str(hit.id),
                    title=f"{hit.technique_id} ({hit.technique_name})",
                    subtitle=hit.tactic,
                    url=hit.url,
                    link=hit.url,
                )
            )

        total = len(flat)
        return SearchResponse(
            query=q,
            total=total,
            incidents=incident_hits,
            events=event_hits,
            investigations=investigation_hits,
            techniques=technique_hits,
            results=flat,
        )


async def count_search_hits(db: AsyncSession) -> int:
    """Small helper used by diagnostics/tests to confirm the DB is queryable."""
    return int((await db.execute(select(func.count()).select_from(Incident))).scalar_one())
