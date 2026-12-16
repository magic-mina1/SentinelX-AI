"""Deterministic, explainable risk scoring.

Pure functions only: same events in, same score out. No LLM involved.
Every point in the score is traceable to a RiskFactor.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from ai.schemas.outputs import EventCategory

LEVEL_MULTIPLIER = 2
LEVEL_POINTS_CAP = 30
FAILURE_TIERS = ((10, 30), (5, 20), (3, 10))  # (min failures, points)
MIN_FAILURES_FOR_PATTERN = 3
SUCCESS_AFTER_FAILURE_POINTS = 25
MULTI_USERNAME_POINTS = 5
PRIV_ESC_POINTS = 10
MAX_SCORE = 100
# Keep identical to the thresholds in apps/api/app/services/correlation_service.py
CRITICAL_THRESHOLD = 85
HIGH_THRESHOLD = 65
MEDIUM_THRESHOLD = 35


@dataclass(frozen=True)
class RiskFactor:
    name: str
    points: int
    detail: str


@dataclass(frozen=True)
class RiskResult:
    score: int
    severity: str
    factors: tuple[RiskFactor, ...]


def _category(event: Any) -> str | None:
    cat = getattr(event, "event_category", None)
    if cat is None:
        return None
    return cat.value if isinstance(cat, EventCategory) else str(cat)


def event_time(event: Any) -> datetime | None:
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
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def severity_from_score(score: int) -> str:
    if score >= CRITICAL_THRESHOLD:
        return "critical"
    if score >= HIGH_THRESHOLD:
        return "high"
    if score >= MEDIUM_THRESHOLD:
        return "medium"
    return "low"


def failures_in(events: list[Any]) -> list[Any]:
    return [e for e in events if _category(e) == EventCategory.authentication_failure.value]


def successes_after_failures(failures: list[Any], all_events: list[Any]) -> list[Any]:
    """Successful logins after the last failure, same username or same source IP."""
    if len(failures) < MIN_FAILURES_FOR_PATTERN:
        return []
    times = [t for t in (event_time(e) for e in failures) if t]
    if not times:
        return []
    last_failure = max(times)
    usernames = {e.username for e in failures if getattr(e, "username", None)}
    src_ips = {e.src_ip for e in failures if getattr(e, "src_ip", None)}
    found: list[Any] = []
    for e in all_events:
        if _category(e) != EventCategory.authentication_success.value:
            continue
        t = event_time(e)
        same_target = (e.username and e.username in usernames) or (
            getattr(e, "src_ip", None) and e.src_ip in src_ips
        )
        if t and t > last_failure and same_target:
            found.append(e)
    return found


def compute_risk(correlated_events: list[Any], all_events: list[Any]) -> RiskResult:
    factors: list[RiskFactor] = []

    if correlated_events:
        top = max(e.rule_level for e in correlated_events)
        pts = min(top * LEVEL_MULTIPLIER, LEVEL_POINTS_CAP)
        if pts:
            factors.append(RiskFactor("max_rule_level", pts, f"Highest Wazuh rule level is {top}"))

    failures = failures_in(correlated_events)
    for min_count, pts in FAILURE_TIERS:
        if len(failures) >= min_count:
            factors.append(RiskFactor("failed_logins", pts, f"{len(failures)} failed logins"))
            break

    later = successes_after_failures(failures, all_events)
    if later:
        factors.append(
            RiskFactor(
                "success_after_failures",
                SUCCESS_AFTER_FAILURE_POINTS,
                "Successful login for the same account/IP after the failures (not confirmed malicious)",
            )
        )

    usernames = {e.username for e in failures if getattr(e, "username", None)}
    if len(usernames) > 1:
        factors.append(
            RiskFactor("multiple_usernames", MULTI_USERNAME_POINTS, f"{len(usernames)} usernames targeted")
        )

    if any(_category(e) == EventCategory.privilege_escalation.value for e in correlated_events):
        factors.append(
            RiskFactor("privilege_escalation", PRIV_ESC_POINTS, "Privilege escalation event present")
        )

    score = min(sum(f.points for f in factors), MAX_SCORE)
    return RiskResult(score=score, severity=severity_from_score(score), factors=tuple(factors))
