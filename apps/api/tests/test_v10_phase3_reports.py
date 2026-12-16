"""v10 Phase 3 report tests: defects (b)-(g), sanitization, 15 A-O sections."""

from datetime import UTC, datetime, timedelta
from io import BytesIO
import json
from uuid import uuid4

import pytest
from app.models.events import Incident, IncidentEvent, SecurityEvent
from app.models.investigations import AttackTechnique, Investigation, ResponseAction
from app.services.report_docx import render_docx
from app.services.report_pdf import render_pdf
from app.services.report_service import ReportService
from app.services.report_types import (
    NOT_AVAILABLE,
    ReportAction,
    ReportDataset,
    ReportEvent,
    ReportIncident,
    ReportSummary,
    ReportTechnique,
)
from docx import Document
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import make_jwt


def _sample_dataset() -> ReportDataset:
    now = datetime(2026, 12, 15, 10, 0, tzinfo=UTC)
    incident_id = uuid4()
    event = ReportEvent(
        event_id=uuid4(),
        occurred_at=now,
        rule_id="5710",
        rule_level=10,
        description="SSH authentication failed <script>alert(1)</script>",
        source="wazuh",
        src_ip="203.0.113.50",
        username="root",
        event_category="authentication_failure",
        incident_id=incident_id,
        incident_title="SSH brute force",
    )
    technique = ReportTechnique(
        incident_id=incident_id,
        tactic="Credential Access",
        technique_id="T1110",
        technique_name="Brute Force",
        confidence=0.9,
    )
    action = ReportAction(
        incident_id=incident_id,
        action_type="recommend_block_ip",
        priority="high",
        description="Block the source IP after analyst approval.",
        approval_status="approved",
    )
    incident = ReportIncident(
        id=incident_id,
        title="SSH brute force <b>attempt</b>",
        severity="high",
        status="open",
        risk_score=100,
        confidence_score=0.9,
        first_seen_at=now - timedelta(hours=2),
        last_seen_at=now,
        summary="Repeated failures followed by likely compromise.",
        event_count=1,
        source_ips=["203.0.113.50"],
        techniques=["T1110"],
        likely_compromise=True,
        compromise_indicators=["event category 'authentication_success'"],
    )
    summary = ReportSummary(
        incidents=1,
        events=1,
        critical=0,
        high=1,
        medium=0,
        low=0,
        open_incidents=1,
        avg_risk_score=100.0,
        log_sources=["wazuh"],
        top_source_ips=[("203.0.113.50", 1)],
        top_rules=[("5710", "SSH authentication failed", 1)],
        techniques=1,
        response_actions=1,
        approved_actions=1,
    )
    return ReportDataset(
        report_id=uuid4(),
        generated_at=now,
        title="SOC Report <script>alert('x')</script>",
        scope="full",
        language="en",
        period_start=now - timedelta(days=1),
        period_end=now,
        classification="CONFIDENTIAL — SOC INTERNAL",
        classification_ar="سري — للاستخدام الداخلي",
        incidents=[incident],
        events=[event],
        techniques=[technique],
        actions=[action],
        summary=summary,
    )


@pytest.mark.parametrize("language", ["en", "ar"])
def test_docx_has_15_sections_mitre_header_placeholders_and_sanitized_text(language):
    dataset = _sample_dataset()
    dataset.language = language
    doc = Document(BytesIO(render_docx(dataset)))
    paragraphs = "\n".join(p.text for p in doc.paragraphs)
    tables = "\n".join(
        cell.text for table in doc.tables for row in table.rows for cell in row.cells
    )
    full_text = paragraphs + "\n" + tables
    for letter in "ABCDEFGHIJKLMNO":
        assert f"{letter}. " in paragraphs, f"missing section {letter}"
    assert NOT_AVAILABLE in full_text
    assert "<script" not in full_text and "alert(" not in full_text
    assert "<b>" not in full_text
    if language == "en":
        assert "Incident ID" in full_text and "Technique ID" in full_text
        assert NOT_AVAILABLE in paragraphs
        assert "1 Technique" in full_text
        assert "T1110 (Brute Force)" in full_text
        assert "reverse chronological" in paragraphs.lower()
        assert "Likely compromise" in paragraphs
        assert "1 incidents" not in full_text
        assert "None" not in paragraphs
        # Action label normalization is checked on the standalone action dataset.
        action_ds = _sample_dataset()
        action_ds.actions[0].action_type = "recommend_block_ip"
        action_doc = Document(BytesIO(render_docx(action_ds)))
        action_text = "\n".join(
            cell.text for table in action_doc.tables for row in table.rows for cell in row.cells
        )
        assert "Block IP" in action_text


def test_pdf_renders_sanitized_without_script_markup():
    dataset = _sample_dataset()
    content = render_pdf(dataset)
    assert content.startswith(b"%PDF-")
    assert b"<script" not in content
    assert b"alert(" not in content
    assert len(content) > 5_000


@pytest.mark.asyncio
async def test_report_service_dedupes_actions_escalates_compromise_and_sanitizes(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    now = datetime.now(UTC)
    incident_id = uuid4()
    incident = Incident(
        id=incident_id,
        title="Compromise <script>alert(1)</script> attempt",
        status="open",
        severity="high",
        risk_score=70,
        confidence_score=0.8,
        summary="Evidence of successful authentication.",
        first_seen_at=now - timedelta(hours=2),
        last_seen_at=now,
    )
    event = SecurityEvent(
        id=uuid4(),
        external_event_id="phase3-compromise-1",
        source="wazuh",
        rule_id="5715",
        rule_level=10,
        rule_description="SSH authentication succeeded",
        src_ip="198.51.100.10",
        username="root",
        event_category="authentication_success",
        raw_payload={},
        normalized_payload={},
        occurred_at=now - timedelta(hours=1),
        ingested_at=now,
    )
    investigation_id = uuid4()
    db_session.add_all(
        [
            incident,
            event,
            IncidentEvent(
                incident_id=incident_id,
                event_id=event.id,
                correlation_rule="same_source_ip",
                linked_at=now,
            ),
            Investigation(
                id=investigation_id,
                incident_id=incident_id,
                status="completed",
                trigger_type="manual",
                limitations=[],
                evidence_sufficient=True,
            ),
        ]
    )
    await db_session.flush()
    db_session.add(
        AttackTechnique(
            investigation_id=investigation_id,
            tactic="Credential Access",
            technique_id="T1110",
            technique_name="Brute Force",
            confidence=0.9,
            evidence_ids=[],
            rationale="Successful authentication after failures.",
        )
    )
    for status_value in ("pending", "pending", "approved", "approved"):
        db_session.add(
            ResponseAction(
                incident_id=incident_id,
                investigation_id=investigation_id,
                action_type="recommend_block_ip",
                priority="high",
                description="Block the source IP.",
                operational_risk="low",
                approval_status=status_value,
            )
        )
    await db_session.commit()

    service = ReportService(db_session)
    from app.schemas.reports import ReportRequest

    dataset = await service.build(ReportRequest(incident_ids=[incident_id], scope="full"))
    assert dataset.title is not None and "<script" not in dataset.title
    assert len(dataset.actions) == 2  # deduped block_ip + synthesized contain_host
    block_actions = [a for a in dataset.actions if "block_ip" in a.action_type]
    contain_actions = [a for a in dataset.actions if "contain_host" in a.action_type]
    assert len(block_actions) == 1 and block_actions[0].approval_status == "approved"
    assert len(contain_actions) == 1 and contain_actions[0].approval_status == "pending"
    assert dataset.summary.response_actions == 2
    assert dataset.summary.approved_actions == 1
    incident_out = dataset.incidents[0]
    assert incident_out.likely_compromise is True
    assert incident_out.risk_score == 100  # 70 + 30 escalation bonus capped
    assert "<script" not in incident_out.title
    assert incident_out.compromise_indicators
    preview = service.to_preview(dataset)
    assert preview.incidents[0].likely_compromise is True

    headers = {"Authorization": f"Bearer {make_jwt(role='analyst')}"}
    generated = await client.post(
        "/api/v1/reports/generate",
        json={
            "incident_ids": [str(incident_id)],
            "scope": "full",
            "language": "en",
            "format": "docx",
        },
        headers=headers,
    )
    assert generated.status_code == 200, generated.text
    doc = Document(BytesIO(generated.content))
    text = "\n".join(p.text for p in doc.paragraphs)
    table_text = "\n".join(
        c.text for t in doc.tables for r in t.rows for c in r.cells
    )
    combined = text + "\n" + table_text
    assert "Likely compromise" in combined
    assert "+30" in combined
    assert "1 incident" in combined and "1 incidents" not in combined
    assert "Contain Host" in combined and "Block IP" in combined
    assert "1 Technique" in combined and "T1110 (Brute Force)" in combined
    assert "Incident ID" in combined and "Technique ID" in combined
    assert "reverse chronological" in text.lower()
    assert NOT_AVAILABLE in combined
    for letter in "ABCDEFGHIJKLMNO":
        assert f"{letter}. " in text
    assert "<script" not in combined

    generated_json = await client.post(
        "/api/v1/reports/generate",
        json={
            "incident_ids": [str(incident_id)],
            "scope": "full",
            "language": "en",
            "format": "json",
        },
        headers=headers,
    )
    assert generated_json.status_code == 200, generated_json.text
    assert generated_json.headers["content-type"].startswith("application/json")
    assert generated_json.headers["content-disposition"].endswith(".json\"")
    report_json = json.loads(generated_json.content)
    assert report_json["report_id"]
    assert report_json["summary"]["incidents"] == 1
    assert report_json["incidents"][0]["id"] == str(incident_id)
