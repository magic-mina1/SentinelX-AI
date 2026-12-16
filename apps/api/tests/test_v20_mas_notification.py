"""v20 tests: MAS auto-creates a Notification for likely_compromise / high / critical runs."""

import json
from uuid import uuid4

import pytest
from app.api.v1.mas import get_anthropic_client
from app.core.security import hash_password
from app.models.notifications import Notification
from app.models.users import User
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ai.mas.client import AnthropicMessage
from tests.conftest import make_jwt

EVENT_ID = "evt-2001"
EVENT = {
    "id": EVENT_ID,
    "timestamp": "2026-12-15T10:00:00Z",
    "source": "wazuh",
    "rule_id": "5710",
    "rule_level": 10,
    "description": "SSH authentication failed for root",
    "src_ip": "203.0.113.50",
    "username": "root",
    "event_category": "authentication_failure",
}


def _outputs(verdict: str = "likely_compromise", severity: str = "high") -> dict[str, dict]:
    return {
        "Telemetry / Forensics": {
            "agent": "telemetry_forensics",
            "summary": "Failed SSH authentication was observed from a single source.",
            "key_findings": ["Repeated SSH authentication failure for root."],
            "timeline": [
                {
                    "time": "2026-12-15T10:00:00Z",
                    "event_ids": [EVENT_ID],
                    "description": "SSH authentication failed.",
                }
            ],
            "indicators": ["203.0.113.50", "root"],
            "cited_event_ids": [EVENT_ID],
        },
        "Threat Intel / MITRE": {
            "agent": "threat_intel_mitre",
            "summary": "Activity is consistent with credential access attempts.",
            "techniques": [
                {
                    "technique_id": "T1110",
                    "technique_name": "Brute Force",
                    "tactic": "Credential Access",
                    "evidence_event_ids": [EVENT_ID],
                    "rationale": "Failed SSH authentication attempts.",
                }
            ],
            "cited_event_ids": [EVENT_ID],
        },
        "Offensive / Pentest": {
            "agent": "offensive_pentest",
            "summary": "Adversary may attempt password guessing before access.",
            "attack_paths": ["External attacker brute-forces SSH."],
            "validation_tests": [
                {
                    "name": "SSH rate limit validation",
                    "description": "Confirm fail2ban blocks repeated failures.",
                    "event_ids": [EVENT_ID],
                }
            ],
            "risk_rating": severity if severity in {"low", "medium", "high", "critical"} else "high",
            "cited_event_ids": [EVENT_ID],
        },
        "Lead SOC Commander": {
            "agent": "lead_soc_commander",
            "summary": "SSH brute-force activity with a possible successful login.",
            "verdict": verdict,
            "severity": severity,
            "prioritized_actions": [
                {
                    "action_type": "block_ip",
                    "priority": "high",
                    "description": "Block the source IP after analyst approval.",
                    "requires_approval": True,
                    "event_ids": [EVENT_ID],
                }
            ],
            "cited_event_ids": [EVENT_ID],
            "confidence": 0.82,
        },
    }


class _FakeClient:
    def __init__(self, outputs: dict[str, dict]):
        self.outputs = outputs

    async def create_message(self, **kwargs) -> AnthropicMessage:
        system = kwargs["system"]
        role_key = next(key for key in self.outputs if key in system)
        body = json.dumps(self.outputs[role_key])
        return AnthropicMessage(
            text=f"```json\n{body}\n```",
            model=kwargs["model"],
            stop_reason="end_turn",
            message_id="msg-v20",
            usage={"input_tokens": 100, "output_tokens": 50},
        )


async def _make_analyst(db: AsyncSession) -> User:
    user = User(
        id=uuid4(),
        email=f"mas-v20-{uuid4().hex[:6]}@sentinelx.local",
        full_name="MAS v20 Analyst",
        password_hash=hash_password("LongEnoughPassword1!"),
        role="analyst",
        is_active=True,
    )
    db.add(user)
    await db.commit()
    return user


@pytest.mark.asyncio
async def test_likely_compromise_creates_notification_and_increments_unread(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    analyst = await _make_analyst(db_session)
    headers = {"Authorization": f"Bearer {make_jwt(role='analyst', user_id=str(analyst.id))}"}
    before = await client.get("/api/v1/notifications/unread-count", headers=headers)
    assert before.status_code == 200
    unread_before = before.json()["unread_count"]

    fake = _FakeClient(_outputs("likely_compromise", "high"))
    app = client._transport.app
    app.dependency_overrides[get_anthropic_client] = lambda: fake
    try:
        resp = await client.post(
            "/api/v1/mas/analyze",
            json={"query": "Investigate SSH brute force", "events": [EVENT]},
            headers=headers,
        )
    finally:
        app.dependency_overrides.pop(get_anthropic_client, None)

    assert resp.status_code == 200, resp.text
    run_id = resp.json()["id"]
    assert resp.json()["verdict"] == "likely_compromise"

    rows = (
        (
            await db_session.execute(
                select(Notification).where(
                    Notification.user_id == analyst.id,
                    Notification.type == "mas_likely_compromise",
                )
            )
        )
        .scalars()
        .all()
    )
    assert len(rows) == 1
    note = rows[0]
    assert note.severity == "high"
    assert note.resource_type == "mas_run"
    assert str(note.resource_id) == run_id
    assert note.title == "MAS verdict: likely_compromise (high)"
    assert len(note.message) <= len("Incident ad-hoc: ") + 400
    assert note.is_read is False

    listed = await client.get("/api/v1/notifications", headers=headers)
    assert listed.status_code == 200
    item = next(n for n in listed.json()["items"] if n["type"] == "mas_likely_compromise")
    assert item["link"] == f"/mas?run={run_id}"

    after = await client.get("/api/v1/notifications/unread-count", headers=headers)
    assert after.json()["unread_count"] == unread_before + 1


@pytest.mark.asyncio
async def test_low_and_medium_non_compromise_create_no_notification(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    analyst = await _make_analyst(db_session)
    headers = {"Authorization": f"Bearer {make_jwt(role='analyst', user_id=str(analyst.id))}"}
    app = client._transport.app
    for verdict, severity in (("benign", "low"), ("suspicious", "medium")):
        fake = _FakeClient(_outputs(verdict, severity))
        app.dependency_overrides[get_anthropic_client] = lambda fake=fake: fake
        try:
            resp = await client.post(
                "/api/v1/mas/analyze",
                json={"query": "Investigate SSH events", "events": [EVENT]},
                headers=headers,
            )
        finally:
            app.dependency_overrides.pop(get_anthropic_client, None)
        assert resp.status_code == 200, resp.text

    rows = (
        (await db_session.execute(select(Notification).where(Notification.user_id == analyst.id)))
        .scalars()
        .all()
    )
    assert rows == []
    unread = await client.get("/api/v1/notifications/unread-count", headers=headers)
    assert unread.json()["unread_count"] == 0
