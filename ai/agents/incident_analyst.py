"""Incident Analyst Agent - deterministic synthesis of earlier agent outputs.

Contract: (AgentInput) -> IncidentAnalystOutput
Severity comes from risk_engine. Certainty is never above 'probable'.
"""

from __future__ import annotations

from typing import Any

from ai.risk_engine import (
    compute_risk,
    event_time,
    failures_in,
    successes_after_failures,
)
from ai.schemas.outputs import (
    AgentInput,
    Certainty,
    EventCategory,
    IncidentAnalystOutput,
    Severity,
)

MAX_EVIDENCE_IDS = 20
MAX_TIMELINE_EVENTS = 50


def _as_dict(value: Any) -> dict[str, Any]:
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    return value if isinstance(value, dict) else {}


def _unique(items: list[str]) -> list[str]:
    seen: list[str] = []
    for item in items:
        if item not in seen:
            seen.append(item)
    return seen


def _best_hypothesis(hypotheses: list[dict[str, Any]]) -> dict[str, Any] | None:
    best, best_conf = None, -1.0
    for h in hypotheses:
        confs = [float(t.get("confidence", 0.0)) for t in h.get("techniques", [])]
        top = max(confs) if confs else 0.0
        if top > best_conf:
            best, best_conf = h, top
    return best


def incident_analyst(agent_input: AgentInput) -> IncidentAnalystOutput:
    events = agent_input.events
    if not events:
        raise ValueError("Incident Analyst requires at least one event.")
    if not agent_input.evidence:
        raise ValueError("Incident Analyst requires at least one evidence item.")

    prior = agent_input.prior_outputs
    correlation = _as_dict(prior.get("correlation_agent", {}))
    correlated_ids: set[str] = set()
    for corr in correlation.get("correlations", []):
        correlated_ids.update(corr.get("event_ids", []))
    scope = [e for e in events if e.id in correlated_ids] or list(events)
    scope_ids = {e.id for e in scope}

    hunter = _as_dict(prior.get("threat_hunter", {}))
    hypotheses = [_as_dict(h) for h in hunter.get("hypotheses", [])]

    valid_evidence = [ev.id for ev in agent_input.evidence]
    valid_set = set(valid_evidence)

    hypothesis_evidence: list[str] = []
    techniques: set[str] = set()
    for h in hypotheses:
        hypothesis_evidence.extend(h.get("supporting_evidence", []))
        for t in h.get("techniques", []):
            techniques.add(t.get("technique_id", ""))
            hypothesis_evidence.extend(t.get("evidence_ids", []))
    hypothesis_evidence = [i for i in _unique(hypothesis_evidence) if i in valid_set]

    linked = [ev.id for ev in agent_input.evidence if ev.event_id in scope_ids]
    evidence_ids = (hypothesis_evidence or linked or valid_evidence[:1])[:MAX_EVIDENCE_IDS]
    evidence_sufficient = bool(hypothesis_evidence)

    risk = compute_risk(scope, events)
    failures = failures_in(scope)
    has_success = bool(successes_after_failures(failures, events))
    has_priv_esc = any(
        getattr(e, "event_category", None) == EventCategory.privilege_escalation for e in scope
    )

    if not hypothesis_evidence:
        certainty = Certainty.unknown
    elif (has_success and has_priv_esc) or len(techniques) >= 2:
        certainty = Certainty.probable
    else:
        certainty = Certainty.possible

    confidences = [float(t.get("confidence", 0.0)) for h in hypotheses for t in h.get("techniques", [])]
    confidence = round(min(max(confidences, default=0.0), 1.0), 2)

    best = _best_hypothesis(hypotheses)
    title = (best or {}).get("name") or "Unclassified security activity"

    if certainty is Certainty.unknown:
        conclusion = "Evidence is insufficient to form an attack hypothesis. Manual review is required."
    else:
        conclusion = (
            f"{title}. Certainty: {certainty.value}. Assessment only; no direct proof of attacker activity."
        )

    limitations = _unique([m for h in hypotheses for m in h.get("missing_evidence", [])])
    if certainty is Certainty.unknown:
        limitations.append("No attack hypothesis with supporting evidence was produced.")
    limitations.append("Findings derive from correlated alerts only; no direct proof of attacker activity.")

    ordered = sorted(scope, key=lambda e: (event_time(e) is None, event_time(e)))
    timeline = [e.id for e in ordered][:MAX_TIMELINE_EVENTS]

    risk_factors = [f"Risk score {risk.score}/100 ({risk.severity})"] + [
        f"{f.name}: +{f.points} ({f.detail})" for f in risk.factors
    ]

    return IncidentAnalystOutput(
        agent="incident_analyst",
        title=title[:255],
        severity=Severity(risk.severity),
        confidence=confidence,
        risk_factors=risk_factors,
        evidence_ids=evidence_ids,
        timeline_event_ids=timeline,
        conclusion=conclusion[:1000],
        conclusion_certainty=certainty,
        evidence_sufficient=evidence_sufficient,
        limitations=limitations,
    )
