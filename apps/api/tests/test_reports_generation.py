"""End-to-end tests for SOC report preview and PDF/DOCX generation."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from io import BytesIO
from uuid import UUID, uuid4

import pytest
import pytest_asyncio
from app.models.events import Incident, IncidentEvent, SecurityEvent
from app.models.investigations import AttackTechnique, Investigation, ResponseAction
from docx import Document
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import make_jwt

pytestmark = pytest.mark.asyncio

DOCX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


@pytest.fixture
def auth_headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {make_jwt()}"}


@pytest_asyncio.fixture
async def seeded_report_data(db_session: AsyncSession) -> dict[str, UUID]:
    now = datetime.now(UTC)
    incident_id = uuid4()
    incident = Incident(
        id=incident_id,
        title="Correlated SSH brute force from 203.0.113.50",
        summary="Repeated authentication failures against the root account.",
        status="open",
        severity="high",
        risk_score=71,
        confidence_score=Decimal("0.950"),
        first_seen_at=now - timedelta(hours=3),
        last_seen_at=now - timedelta(hours=1),
        created_at=now - timedelta(hours=3),
        updated_at=now - timedelta(hours=1),
    )
    db_session.add(incident)
    await db_session.flush()

    event_ids: list[UUID] = []
    for index in range(2):
        event_id = uuid4()
        event_ids.append(event_id)
        event = SecurityEvent(
            id=event_id,
            external_event_id=f"report-test-{incident_id}-{index}",
            source="wazuh",
            agent_name="linux-prod-01",
            rule_id="5710",
            rule_level=10,
            rule_description="SSH authentication failed for user root",
            src_ip="203.0.113.50",
            username="root",
            event_category="authentication_failure",
            raw_payload={"test": True},
            normalized_payload={"test": True},
            occurred_at=now - timedelta(hours=2, minutes=index),
            ingested_at=now - timedelta(hours=2),
        )
        db_session.add(event)
        db_session.add(
            IncidentEvent(
                incident_id=incident_id,
                event_id=event_id,
                correlation_rule="same_source_ip",
                linked_at=now - timedelta(hours=1),
            )
        )

    investigation_id = uuid4()
    db_session.add(
        Investigation(
            id=investigation_id,
            incident_id=incident_id,
            status="completed",
            trigger_type="manual",
            executive_summary="Credential access attempt blocked by rate limiting.",
            limitations=[],
            evidence_sufficient=True,
            started_at=now - timedelta(hours=2),
            completed_at=now - timedelta(hours=1),
            created_at=now - timedelta(hours=2),
        )
    )
    await db_session.flush()
    db_session.add(
        AttackTechnique(
            investigation_id=investigation_id,
            tactic="Credential Access",
            technique_id="T1110",
            technique_name="Brute Force",
            confidence=Decimal("0.900"),
            evidence_ids=[],
            rationale="Multiple failed authentications from one source.",
        )
    )
    db_session.add(
        ResponseAction(
            incident_id=incident_id,
            investigation_id=investigation_id,
            action_type="recommend_block_ip",
            priority="medium",
            description="Block the source IP after analyst approval.",
            operational_risk="Low: single source IP.",
            approval_status="approved",
            approved_at=now - timedelta(hours=1),
        )
    )
    await db_session.commit()
    return {"incident_id": incident_id, "event_id": event_ids[0]}


async def _post(client: AsyncClient, path: str, body: dict, headers: dict[str, str]):
    return await client.post(f"/api/v1/reports/{path}", json=body, headers=headers)


async def test_report_preview_uses_correlated_events(
    client: AsyncClient, seeded_report_data, auth_headers
):
    incident_id = seeded_report_data["incident_id"]
    response = await _post(
        client,
        "preview",
        {
            "incident_ids": [str(incident_id)],
            "scope": "full",
            "language": "en",
            "format": "pdf",
        },
        auth_headers,
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["summary"]["incidents"] == 1
    assert payload["summary"]["events"] == 2
    assert payload["incidents"][0]["event_count"] == 2
    assert payload["incidents"][0]["source_ips"] == ["203.0.113.50"]
    assert payload["incidents"][0]["techniques"] == ["T1110"]
    assert len(payload["timeline"]) == 2
    assert payload["timeline"][0]["incident_id"] == str(incident_id)
    assert payload["summary"]["response_actions"] == 1
    assert payload["summary"]["approved_actions"] == 1
    assert payload["techniques"][0]["technique_id"] == "T1110"


async def test_report_preview_without_filters_returns_period(
    client: AsyncClient, seeded_report_data, auth_headers
):
    response = await _post(
        client,
        "preview",
        {"scope": "executive", "language": "ar"},
        auth_headers,
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["summary"]["incidents"] == 1
    assert payload["language"] == "ar"


async def test_generate_pdf_is_valid_and_named(
    client: AsyncClient, seeded_report_data, auth_headers
):
    response = await _post(
        client,
        "generate",
        {"scope": "full", "language": "en", "format": "pdf"},
        auth_headers,
    )
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "application/pdf"
    disposition = response.headers["content-disposition"]
    assert disposition.startswith('attachment; filename="SentinelX-SOC-Report-')
    assert disposition.endswith('.pdf"')
    assert response.headers["x-report-id"]
    data = response.content
    assert data.startswith(b"%PDF-")
    assert b"%%EOF" in data[-1024:]
    assert len(data) > 5_000


async def test_generate_pdf_arabic_embeds_arabic_font(
    client: AsyncClient, seeded_report_data, auth_headers
):
    response = await _post(
        client,
        "generate",
        {"scope": "full", "language": "ar", "format": "pdf"},
        auth_headers,
    )
    assert response.status_code == 200, response.text
    assert response.content.startswith(b"%PDF-")
    assert b"Amiri" in response.content
    assert b"FontFile2" in response.content


async def test_generate_bilingual_pdf_has_more_pages_than_english(
    client: AsyncClient, seeded_report_data, auth_headers
):
    english = await _post(
        client,
        "generate",
        {"scope": "technical", "language": "en", "format": "pdf"},
        auth_headers,
    )
    bilingual = await _post(
        client,
        "generate",
        {"scope": "technical", "language": "bilingual", "format": "pdf"},
        auth_headers,
    )
    assert english.status_code == 200 and bilingual.status_code == 200
    assert len(bilingual.content) > len(english.content)


async def test_generate_docx_is_editable_with_rtl_and_page_fields(
    client: AsyncClient, seeded_report_data, auth_headers
):
    response = await _post(
        client,
        "generate",
        {"scope": "full", "language": "ar", "format": "docx"},
        auth_headers,
    )
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == DOCX_MEDIA_TYPE
    assert response.content.startswith(b"PK")
    document = Document(BytesIO(response.content))
    assert document.tables
    all_text = "\n".join(paragraph.text for paragraph in document.paragraphs)
    table_text = "\n".join(
        cell.text for table in document.tables for row in table.rows for cell in row.cells
    )
    assert "تقرير الحوادث الأمنية" in all_text
    assert any("\u0600" <= char <= "\u06ff" for char in table_text)
    import zipfile

    with zipfile.ZipFile(BytesIO(response.content)) as archive:
        document_xml = archive.read("word/document.xml").decode("utf-8")
        footer_xml = archive.read("word/footer1.xml").decode("utf-8")
    assert "<w:bidi/>" in document_xml
    assert "<w:rtl/>" in document_xml
    assert "PAGE" in footer_xml and "NUMPAGES" in footer_xml


async def test_log_sources_endpoint(client: AsyncClient, seeded_report_data, auth_headers):
    response = await client.get("/api/v1/reports/log-sources", headers=auth_headers)
    assert response.status_code == 200
    assert response.json()["sources"] == ["wazuh"]


@pytest.mark.parametrize("path", ["preview", "generate"])
async def test_report_generation_requires_auth(client: AsyncClient, path):
    response = await client.post(
        f"/api/v1/reports/{path}",
        json={"scope": "full", "language": "en", "format": "pdf"},
    )
    assert response.status_code in (401, 403)


@pytest.mark.parametrize(
    "body",
    [
        {
            "start_date": "2025-01-01T00:00:00Z",
            "end_date": "2026-06-01T00:00:00Z",
        },
        {"format": "exe"},
        {"scope": "everything"},
        {"language": "fr"},
        {"severities": ["high", "high", "high", "high", "high"]},
    ],
)
async def test_report_generation_rejects_invalid_input(
    client: AsyncClient, auth_headers, body
):
    response = await _post(client, "preview", body, auth_headers)
    assert response.status_code == 422


async def test_report_generation_with_no_matches_still_renders(
    client: AsyncClient, seeded_report_data, auth_headers
):
    response = await _post(
        client,
        "generate",
        {
            "severities": ["critical"],
            "scope": "executive",
            "language": "en",
            "format": "pdf",
        },
        auth_headers,
    )
    assert response.status_code == 200, response.text
    assert response.content.startswith(b"%PDF-")
