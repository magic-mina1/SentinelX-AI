"""Tests for v17 enhanced global search: all entity types, deep links, empty query."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from app.models.events import Incident, SecurityEvent
from app.models.investigations import AttackTechnique, Investigation
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import make_jwt


def _h(role: str = "analyst") -> dict[str, str]:
    return {"Authorization": f"Bearer {make_jwt(role)}"}


async def _seed_all(db_session: AsyncSession) -> dict[str, str]:
    now = datetime.now(UTC)
    incident = Incident(
        title="SSH brute force on prod-web",
        summary="Repeated SSH failures from scanner",
        status="open",
        severity="high",
        risk_score=70,
        confidence_score=0.8,
        first_seen_at=now - timedelta(minutes=5),
        last_seen_at=now,
    )
    db_session.add(incident)
    await db_session.flush()
    external_id = f"v17-ext-{uuid4().hex}"
    event = SecurityEvent(
        external_event_id=external_id,
        source="wazuh",
        rule_id="5710",
        rule_level=10,
        rule_description="SSH authentication failed for root",
        src_ip="203.0.113.50",
        username="root",
        agent_name="linux-prod-01",
        raw_payload={},
        normalized_payload={},
        occurred_at=now,
        ingested_at=now,
    )
    db_session.add(event)
    investigation = Investigation(
        id=uuid4(),
        incident_id=incident.id,
        status="completed",
        trigger_type="manual",
        executive_summary="SSH brute force investigation summary",
        limitations=[],
        evidence_sufficient=True,
    )
    db_session.add(investigation)
    await db_session.flush()
    db_session.add(
        AttackTechnique(
            investigation_id=investigation.id,
            tactic="Credential Access",
            technique_id="T1110",
            technique_name="Brute Force",
            confidence=0.9,
            evidence_ids=[],
            rationale="SSH failures",
        )
    )
    await db_session.commit()
    return {
        "incident_id": str(incident.id),
        "event_id": str(event.id),
        "investigation_id": str(investigation.id),
        "external_id": external_id,
    }


@pytest.mark.asyncio
async def test_search_returns_all_types_with_links(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    ids = await _seed_all(db_session)
    res = await client.get("/api/v1/search?q=SSH&limit=10", headers=_h("viewer"))
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["query"] == "SSH"
    assert body["total"] == len(body["results"])
    by_type = {item["type"]: item for item in body["results"]}
    assert {"incident", "event", "investigation"} <= set(by_type)
    assert by_type["incident"]["link"] == f"/incident-center?incident={ids['incident_id']}"
    assert by_type["incident"]["severity"] == "high"
    assert by_type["incident"]["status"] == "open"
    assert by_type["event"]["link"] == f"/live-events?event={ids['event_id']}"
    assert by_type["event"]["timestamp"] is not None
    assert by_type["event"]["title"].lower().find("ssh") >= 0
    assert by_type["investigation"]["link"] == (
        f"/investigation-room?investigation={ids['investigation_id']}"
    )
    # existing response keys stay for backward compatibility
    assert len(body["incidents"]) == 1
    assert len(body["events"]) == 1
    assert len(body["investigations"]) == 1

    tech_res = await client.get("/api/v1/search?q=T1110", headers=_h("viewer"))
    technique = [i for i in tech_res.json()["results"] if i["type"] == "technique"][0]
    assert technique["link"] == (
        f"/attack-timeline?technique=T1110&incident={ids['incident_id']}"
    )
    assert len(tech_res.json()["techniques"]) == 1


@pytest.mark.asyncio
async def test_search_by_ip_and_technique_and_external_id(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    ids = await _seed_all(db_session)
    by_ip = await client.get("/api/v1/search?q=203.0.113.50", headers=_h("viewer"))
    types = {item["type"] for item in by_ip.json()["results"]}
    assert "event" in types

    by_tid = await client.get("/api/v1/search?q=T1110", headers=_h("viewer"))
    assert any(item["type"] == "technique" for item in by_tid.json()["results"])

    by_ext = await client.get(
        f"/api/v1/search?q={ids['external_id']}", headers=_h("viewer")
    )
    assert any(item["type"] == "event" for item in by_ext.json()["results"])


@pytest.mark.asyncio
async def test_search_empty_query_returns_empty_result(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await _seed_all(db_session)
    res = await client.get("/api/v1/search?q=%20%20", headers=_h("viewer"))
    assert res.status_code == 200
    body = res.json()
    assert body["query"] == ""
    assert body["total"] == 0
    assert body["results"] == []


@pytest.mark.asyncio
async def test_search_requires_auth(client: AsyncClient) -> None:
    res = await client.get("/api/v1/search?q=ssh")
    assert res.status_code == 401
