"""Data access repository for security events and incidents."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.integrations.wazuh_parser import NormalizedEventData
from app.models.events import Incident, IncidentEvent, SecurityEvent


class EventRepository:
    """Encapsulates SQLAlchemy queries for events and correlated incidents."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_external_id(self, external_event_id: str) -> SecurityEvent | None:
        stmt = select(SecurityEvent).where(SecurityEvent.external_event_id == external_event_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_event_by_id(self, event_id: UUID) -> SecurityEvent | None:
        stmt = select(SecurityEvent).where(SecurityEvent.id == event_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_incident_id_for_event(self, event_id: UUID) -> UUID | None:
        stmt = select(IncidentEvent.incident_id).where(IncidentEvent.event_id == event_id).limit(1)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def create_event(self, data: NormalizedEventData) -> SecurityEvent:
        event = SecurityEvent(
            external_event_id=data.external_event_id,
            source=data.source,
            agent_id=data.agent_id,
            agent_name=data.agent_name,
            rule_id=data.rule_id,
            rule_level=data.rule_level,
            rule_description=data.rule_description,
            src_ip=data.src_ip,
            dst_ip=data.dst_ip,
            username=data.username,
            event_category=data.event_category,
            raw_payload=data.raw_payload,
            normalized_payload=data.normalized_payload,
            occurred_at=data.occurred_at,
        )
        self.session.add(event)
        await self.session.flush()
        return event

    async def list_events(
        self,
        *,
        page: int = 1,
        limit: int = 20,
        severity: int | None = None,
        src_ip: str | None = None,
        agent_id: str | None = None,
        rule_id: str | None = None,
        from_dt: datetime | None = None,
        to_dt: datetime | None = None,
    ) -> tuple[list[SecurityEvent], int]:
        filters = []
        if severity is not None:
            filters.append(SecurityEvent.rule_level >= severity)
        if src_ip:
            filters.append(SecurityEvent.src_ip == src_ip)
        if agent_id:
            filters.append(SecurityEvent.agent_id == agent_id)
        if rule_id:
            filters.append(SecurityEvent.rule_id == rule_id)
        if from_dt:
            filters.append(SecurityEvent.occurred_at >= from_dt)
        if to_dt:
            filters.append(SecurityEvent.occurred_at <= to_dt)

        base_stmt: Select[tuple[SecurityEvent]] = select(SecurityEvent)
        count_stmt = select(func.count()).select_from(SecurityEvent)
        if filters:
            condition = and_(*filters)
            base_stmt = base_stmt.where(condition)
            count_stmt = count_stmt.where(condition)

        total = int((await self.session.execute(count_stmt)).scalar_one())
        stmt = (
            base_stmt.order_by(SecurityEvent.occurred_at.desc())
            .offset((page - 1) * limit)
            .limit(limit)
        )
        items = list((await self.session.execute(stmt)).scalars().all())
        return items, total

    async def find_candidate_incident(
        self,
        *,
        window_start: datetime,
        src_ip: str | None,
        agent_id: str | None,
        username: str | None,
    ) -> Incident | None:
        """Find an open/investigating incident within the time window sharing key entities."""
        entity_clauses = []
        if src_ip:
            entity_clauses.append(SecurityEvent.src_ip == src_ip)
        if agent_id:
            entity_clauses.append(SecurityEvent.agent_id == agent_id)
        if username:
            entity_clauses.append(SecurityEvent.username == username)

        if not entity_clauses:
            return None

        stmt = (
            select(Incident)
            .join(IncidentEvent, IncidentEvent.incident_id == Incident.id)
            .join(SecurityEvent, SecurityEvent.id == IncidentEvent.event_id)
            .where(
                Incident.status.in_(["open", "investigating"]),
                Incident.last_seen_at >= window_start,
                or_(*entity_clauses),
            )
            .order_by(Incident.last_seen_at.desc())
            .limit(1)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_incident_events(self, incident_id: UUID) -> list[SecurityEvent]:
        stmt = (
            select(SecurityEvent)
            .join(IncidentEvent, IncidentEvent.event_id == SecurityEvent.id)
            .where(IncidentEvent.incident_id == incident_id)
            .order_by(SecurityEvent.occurred_at.asc())
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def list_incidents(
        self,
        *,
        page: int = 1,
        limit: int = 20,
        status: str | None = None,
        severity: str | None = None,
    ) -> tuple[list[Incident], int]:
        filters = []
        if status:
            filters.append(Incident.status == status)
        if severity:
            filters.append(Incident.severity == severity)

        base_stmt = select(Incident)
        count_stmt = select(func.count()).select_from(Incident)
        if filters:
            condition = and_(*filters)
            base_stmt = base_stmt.where(condition)
            count_stmt = count_stmt.where(condition)

        total = int((await self.session.execute(count_stmt)).scalar_one())
        stmt = (
            base_stmt.order_by(Incident.created_at.desc())
            .offset((page - 1) * limit)
            .limit(limit)
        )
        items = list((await self.session.execute(stmt)).scalars().all())
        return items, total

    async def get_incident_by_id(self, incident_id: UUID) -> Incident | None:
        stmt = select(Incident).where(Incident.id == incident_id)
        return (await self.session.execute(stmt)).scalar_one_or_none()
