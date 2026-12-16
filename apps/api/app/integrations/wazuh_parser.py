"""Deterministic Wazuh alert parser and normalizer."""

import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from app.schemas.events import EventCategory, WazuhAlertIngestRequest


@dataclass(frozen=True)
class NormalizedEventData:
    """Normalized fields ready for persistence in security_events."""

    external_event_id: str
    source: str
    agent_id: str | None
    agent_name: str | None
    rule_id: str
    rule_level: int
    rule_description: str
    src_ip: str | None
    dst_ip: str | None
    username: str | None
    event_category: str
    raw_payload: dict[str, Any]
    normalized_payload: dict[str, Any]
    occurred_at: datetime


def _first_non_empty(*values: Any, max_length: int = 255) -> str | None:
    for val in values:
        if isinstance(val, str):
            stripped = val.strip()
            if 0 < len(stripped) <= max_length:
                return stripped
    return None


def _compute_fallback_external_id(payload: WazuhAlertIngestRequest) -> str:
    agent_id = payload.agent.id if payload.agent and payload.agent.id else ""
    raw_key = f"{payload.timestamp.isoformat()}|{agent_id}|{payload.rule.id}|{payload.full_log or ''}"
    digest = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()[:24]
    return f"wazuh-sha256-{digest}"


def classify_event_category(groups: list[str], description: str) -> EventCategory:
    """Map Wazuh rule groups/description deterministically to EventCategory."""
    lower_groups = {g.lower() for g in groups}
    desc = description.lower()

    if (
        "authentication_failed" in lower_groups
        or "invalid_login" in lower_groups
        or ("failed" in desc and "ssh" in desc)
    ):
        return EventCategory.AUTHENTICATION_FAILURE
    if "authentication_success" in lower_groups or (
        "accepted" in desc and ("ssh" in desc or "login" in desc)
    ):
        return EventCategory.AUTHENTICATION_SUCCESS
    if "sudo" in lower_groups or "privilege_escalation" in lower_groups or "sudo" in desc:
        return EventCategory.PRIVILEGE_ESCALATION
    if "syscheck" in lower_groups or "fim" in lower_groups:
        return EventCategory.FILE_MODIFICATION
    if "malware" in lower_groups or "rootcheck" in lower_groups or "virustotal" in lower_groups:
        return EventCategory.MALWARE_DETECTION
    if "firewall" in lower_groups or "ids" in lower_groups or "network" in lower_groups:
        return EventCategory.NETWORK_CONNECTION
    if "audit" in lower_groups or "process" in desc or "command" in desc:
        return EventCategory.PROCESS_EXECUTION
    if "pci_dss" in lower_groups or "gdpr" in lower_groups or "policy" in desc:
        return EventCategory.POLICY_VIOLATION
    return EventCategory.OTHER


def normalize_wazuh_alert(payload: WazuhAlertIngestRequest) -> NormalizedEventData:
    """Convert an incoming Wazuh alert into the Unified Security Event model."""
    external_id = _first_non_empty(payload.external_event_id, payload.id) or _compute_fallback_external_id(
        payload
    )
    occurred_at = payload.timestamp.astimezone(UTC)

    data = payload.data or {}
    agent_id = _first_non_empty(payload.agent.id if payload.agent else None)
    agent_name = _first_non_empty(payload.agent.name if payload.agent else None)
    src_ip = _first_non_empty(data.get("srcip"), data.get("src_ip"), max_length=64)
    dst_ip = _first_non_empty(
        data.get("dstip"),
        data.get("dst_ip"),
        max_length=64,
    )
    username = _first_non_empty(
        data.get("srcuser"), data.get("dstuser"), data.get("user"), data.get("username")
    )

    category = classify_event_category(payload.rule.groups, payload.rule.description)
    raw_payload = payload.raw_payload if payload.raw_payload is not None else payload.model_dump(mode="json")

    normalized_payload = {
        "external_event_id": external_id,
        "source": payload.source,
        "occurred_at": occurred_at.isoformat(),
        "event_category": category.value,
        "rule_id": payload.rule.id,
        "rule_level": payload.rule.level,
        "rule_description": payload.rule.description,
        "agent_id": agent_id,
        "agent_name": agent_name,
        "src_ip": src_ip,
        "dst_ip": dst_ip,
        "username": username,
        "tags": list(payload.rule.groups),
    }

    return NormalizedEventData(
        external_event_id=external_id,
        source=payload.source,
        agent_id=agent_id,
        agent_name=agent_name,
        rule_id=payload.rule.id,
        rule_level=payload.rule.level,
        rule_description=payload.rule.description,
        src_ip=src_ip,
        dst_ip=dst_ip,
        username=username,
        event_category=category.value,
        raw_payload=raw_payload,
        normalized_payload=normalized_payload,
        occurred_at=occurred_at,
    )
