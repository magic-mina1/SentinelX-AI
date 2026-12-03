"""Threat Hunter Agent - deterministic, evidence-backed MITRE mapping.

Contract: (AgentInput) -> ThreatHunterOutput
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from ai.schemas.outputs import (
    AgentInput,
    EventCategory,
    Hypothesis,
    Technique,
    ThreatHunterOutput,
)

BRUTE_FORCE_MIN_FAILURES = 3
BRUTE_FORCE_BASE_CONFIDENCE = 0.60
BRUTE_FORCE_MAX_CONFIDENCE = 0.90
BRUTE_FORCE_SATURATION = 10
MULTI_TARGET_BONUS = 0.02
PRIV_ESC_CONFIDENCE = 0.60
MAX_EVIDENCE_IDS = 10


def _as_dict(value: Any) -> dict[str, Any]:
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    return value if isinstance(value, dict) else {}


def _category(event: Any) -> str | None:
    cat = getattr(event, "event_category", None)
    if cat is None:
        return None
    return cat.value if isinstance(cat, EventCategory) else str(cat)


def _ts(event: Any) -> datetime | None:
    raw = getattr(event, "occurred_at", None)
    if isinstance(raw, datetime):
        dt = raw
    elif isinstance(raw, str):
        try:
            dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            return None
    else:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def brute_force_confidence(failures: int, distinct_usernames: int) -> float:
    """Computed (not fixed) confidence: grows with failure count, capped."""
    if failures < BRUTE_FORCE_MIN_FAILURES:
        return 0.0
    span = BRUTE_FORCE_MAX_CONFIDENCE - BRUTE_FORCE_BASE_CONFIDENCE
    steps = BRUTE_FORCE_SATURATION - BRUTE_FORCE_MIN_FAILURES
    progress = min(failures - BRUTE_FORCE_MIN_FAILURES, steps) / steps
    conf = BRUTE_FORCE_BASE_CONFIDENCE + span * progress
    if distinct_usernames > 1:
        conf += MULTI_TARGET_BONUS
    return round(min(conf, BRUTE_FORCE_MAX_CONFIDENCE + MULTI_TARGET_BONUS), 2)


def _correlated_event_ids(correlation: dict[str, Any]) -> set[str]:
    ids: set[str] = set()
    for corr in correlation.get("correlations", []):
        ids.update(corr.get("event_ids", []))
    return ids


def _linked_evidence_ids(evidence: list[Any], correlated_ids: set[str]) -> list[str]:
    """Only real EvidenceItem ids linked to correlated events. No fallback."""
    out: list[str] = []
    for item in evidence:
        ev_id = getattr(item, "id", None)
        if ev_id and getattr(item, "event_id", None) in correlated_ids and ev_id not in out:
            out.append(ev_id)
    return out[:MAX_EVIDENCE_IDS]


def _brute_force_hypothesis(
    all_events: list[Any], correlated: list[Any], evidence_ids: list[str]
) -> Hypothesis | None:
    failures = [e for e in correlated if _category(e) == EventCategory.authentication_failure.value]
    if len(failures) < BRUTE_FORCE_MIN_FAILURES:
        return None

    usernames = {e.username for e in failures if getattr(e, "username", None)}
    src_ips = {e.src_ip for e in failures if getattr(e, "src_ip", None)}
    conf = brute_force_confidence(len(failures), len(usernames))

    failure_times = [t for t in (_ts(e) for e in failures) if t]
    last_failure = max(failure_times) if failure_times else None
    later_success = []
    if last_failure:
        for e in all_events:
            if _category(e) != EventCategory.authentication_success.value:
                continue
            t = _ts(e)
            same_target = (e.username and e.username in usernames) or (
                getattr(e, "src_ip", None) and e.src_ip in src_ips
            )
            if t and t > last_failure and same_target:
                later_success.append(e)

    rationale = (
        f"{len(failures)} authentication failure(s) from {len(src_ips)} source IP(s) "
        f"targeting {len(usernames)} username(s) among correlated events."
    )
    if later_success:
        rationale += (
            " A successful login for the same account/IP followed the failures "
            f"(event ids: {', '.join(e.id for e in later_success)}). Not confirmed as malicious."
        )
        name = "Possible account compromise after brute force (unconfirmed)"
        missing = [
            "Confirm the successful login was not performed by the legitimate account owner",
            "User activity logs after the successful login",
        ]
    else:
        name = "Possible brute force"
        missing = [
            "Confirm whether a successful login followed the failed attempts",
            "User activity logs after the failed attempts",
        ]

    technique = Technique(
        technique_id="T1110",
        technique_name="Brute Force",
        tactic="Credential Access",
        evidence_ids=list(evidence_ids),
        confidence=conf,
        rationale=rationale,
    )
    return Hypothesis(
        name=name,
        techniques=[technique],
        supporting_evidence=list(evidence_ids),
        missing_evidence=missing,
    )


def _priv_esc_hypothesis(correlated: list[Any], evidence_ids: list[str]) -> Hypothesis | None:
    hits = [e for e in correlated if _category(e) == EventCategory.privilege_escalation.value]
    if not hits:
        return None
    technique = Technique(
        technique_id="T1068",
        technique_name="Exploitation for Privilege Escalation",
        tactic="Privilege Escalation",
        evidence_ids=list(evidence_ids),
        confidence=PRIV_ESC_CONFIDENCE,
        rationale=f"{len(hits)} privilege escalation event(s) among correlated events; exploitation not confirmed.",
    )
    return Hypothesis(
        name="Possible privilege escalation",
        techniques=[technique],
        supporting_evidence=list(evidence_ids),
        missing_evidence=["Confirm the escalation method and the resulting privileges"],
    )


def threat_hunter(agent_input: AgentInput) -> ThreatHunterOutput:
    """Generate evidence-backed attack hypotheses from correlated events only."""
    empty = ThreatHunterOutput(agent="threat_hunter", hypotheses=[])

    correlation = _as_dict(agent_input.prior_outputs.get("correlation_agent", {}))
    correlated_ids = _correlated_event_ids(correlation)
    if not correlated_ids:
        return empty

    correlated = [e for e in agent_input.events if getattr(e, "id", None) in correlated_ids]
    evidence_ids = _linked_evidence_ids(agent_input.evidence, correlated_ids)
    if not correlated or not evidence_ids:
        return empty

    hypotheses = [
        h
        for h in (
            _brute_force_hypothesis(agent_input.events, correlated, evidence_ids),
            _priv_esc_hypothesis(correlated, evidence_ids),
        )
        if h
    ]
    return ThreatHunterOutput(agent="threat_hunter", hypotheses=hypotheses)