"""Deterministic, offline Sigma-style pre-triage for the Log Analyst.

Standard library only: no PyYAML, no network, no rule downloads. A small,
curated rule set covers the highest-signal behaviours the SOC cares about and
maps each to a validated MITRE ATT&CK technique id. The engine produces
``SigmaHint`` objects plus a compact XML block that is injected into the LLM
prompt as *supporting* evidence, never as a verdict.

Every technique id must match ``^T\\d{4}(\\.\\d{3})?$``. The curated table is
validated at import time so a typo fails fast instead of leaking into prompts.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
import re
from typing import Any
from xml.sax.saxutils import escape

from ai.ioc_extractor import iter_telemetry_texts

__all__ = [
    "SIGMA_RULES",
    "SigmaHint",
    "SigmaRule",
    "run_sigma_pre_triage",
    "render_sigma_hints",
    "validate_technique_id",
]

TECHNIQUE_ID_RE = re.compile(r"^T\d{4}(\.\d{3})?$")


def validate_technique_id(technique_id: str) -> str:
    """Return the id when valid, otherwise raise ``ValueError``."""

    if not TECHNIQUE_ID_RE.fullmatch(technique_id):
        raise ValueError(f"invalid MITRE ATT&CK technique id: {technique_id!r}")
    return technique_id


@dataclass(frozen=True)
class SigmaRule:
    rule_id: str
    title: str
    technique_id: str
    category: str
    severity: str
    pattern: re.Pattern[str]

    def __post_init__(self) -> None:
        validate_technique_id(self.technique_id)


@dataclass(frozen=True)
class SigmaHint:
    rule_id: str
    title: str
    technique_id: str
    category: str
    severity: str
    matched_fields: tuple[str, ...]

    def as_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "title": self.title,
            "technique_id": self.technique_id,
            "category": self.category,
            "severity": self.severity,
            "matched_fields": list(self.matched_fields),
        }


# ---------------------------------------------------------------------------
# Curated rule set (stdlib regex; deterministic ordering)
# ---------------------------------------------------------------------------

SIGMA_RULES: tuple[SigmaRule, ...] = (
    SigmaRule(
        rule_id="sx-encoded-powershell",
        title="Encoded or obfuscated PowerShell execution",
        technique_id="T1059.001",
        category="execution",
        severity="high",
        pattern=re.compile(
            r"(?i)(?:powershell|pwsh)(?:\.exe)?\s+(?:-\w+\s+)*-e(?:nc(?:odedcommand)?)?\b"
            r"|-encodedcommand\b|-nop\b.*-w\s+hidden"
            r"|frombase64string|invoke-expression|\biex\b"
        ),
    ),
    SigmaRule(
        rule_id="sx-lolbin-proxy-execution",
        title="LOLBin proxy execution",
        technique_id="T1218",
        category="defense_evasion",
        severity="medium",
        pattern=re.compile(
            r"(?i)\bcertutil\s+-urlcache\b|\bmshta(?:\.exe)?\s+https?:"
            r"|\brundll32(?:\.exe)?\s+\S+,\s*\w+|\bregsvr32(?:\.exe)?\s+/i:"
            r"|\bbitsadmin(?:\.exe)?\s+/transfer"
        ),
    ),
    SigmaRule(
        rule_id="sx-shell-command-abuse",
        title="Shell interpreter abuse",
        technique_id="T1059.003",
        category="execution",
        severity="medium",
        pattern=re.compile(
            r"(?i)\bcmd(?:\.exe)?\s+/c\b|\bwscript(?:\.exe)?\b|\bcscript(?:\.exe)?\b"
            r"|\bwmic\s+process\s+call\s+create\b"
        ),
    ),
    SigmaRule(
        rule_id="sx-lsass-credential-dump",
        title="LSASS memory credential access",
        technique_id="T1003.001",
        category="credential_access",
        severity="critical",
        pattern=re.compile(
            r"(?i)\blsass(?:\.exe)?\b.*(?:dump|comsvcs|procdump|minidump)"
            r"|mimikatz|sekurlsa|procdump(?:\.exe)?\s+.*lsass"
        ),
    ),
    SigmaRule(
        rule_id="sx-sam-credential-dump",
        title="SAM or shadow credential access",
        technique_id="T1003.002",
        category="credential_access",
        severity="critical",
        pattern=re.compile(
            r"(?i)/etc/shadow\b|reg(?:\.exe)?\s+save\s+hklm\\sam\b"
            r"|hklm\\sam\b|ntds\.dit\b"
        ),
    ),
    SigmaRule(
        rule_id="sx-brute-force-auth",
        title="Repeated authentication failures",
        technique_id="T1110.001",
        category="credential_access",
        severity="medium",
        pattern=re.compile(
            r"(?i)failed\s+password|authentication\s+failure|invalid\s+user"
            r"|4625\b.*(?:failure|failed)|too\s+many\s+(?:authentication\s+)?failures"
        ),
    ),
    SigmaRule(
        rule_id="sx-password-spray",
        title="Password spraying across accounts",
        technique_id="T1110",
        category="credential_access",
        severity="high",
        pattern=re.compile(
            r"(?i)password\s+spray|spraying|multiple\s+accounts.*failed"
            r"|distributed\s+(?:logon|login)\s+failures"
        ),
    ),
    SigmaRule(
        rule_id="sx-service-creation",
        title="Suspicious service installation",
        technique_id="T1543.003",
        category="persistence",
        severity="high",
        pattern=re.compile(
            r"(?i)\b7045\b|\bsc(?:\.exe)?\s+create\b|new-service\b"
            r"|service\s+installed.*(?:temp|users|public)"
        ),
    ),
    SigmaRule(
        rule_id="sx-scheduled-task",
        title="Scheduled task persistence",
        technique_id="T1053.005",
        category="persistence",
        severity="medium",
        pattern=re.compile(
            r"(?i)\b4698\b|\bschtasks(?:\.exe)?\s+/create\b|register-scheduledtask\b"
        ),
    ),
    SigmaRule(
        rule_id="sx-sudo-abuse",
        title="Sudo privilege abuse",
        technique_id="T1548.003",
        category="privilege_escalation",
        severity="high",
        pattern=re.compile(
            r"(?i)sudoers\b|sudo\s+-\w|sudo\s+su\b|sudo\s+.*(?:bash|sh)\b"
            r"|incorrect\s+password\s+attempt.*sudo"
        ),
    ),
    SigmaRule(
        rule_id="sx-suid-binary",
        title="SUID binary manipulation",
        technique_id="T1548.001",
        category="privilege_escalation",
        severity="high",
        pattern=re.compile(r"(?i)chmod\s+(?:u\+s|[0-7]?[4-7][0-7]{3})\b|-rws\b|\bsuid\b"),
    ),
    SigmaRule(
        rule_id="sx-windows-log-cleared",
        title="Windows event log cleared",
        technique_id="T1070.001",
        category="defense_evasion",
        severity="high",
        pattern=re.compile(
            r"(?i)\b1102\b|wevtutil(?:\.exe)?\s+cl\b|clear-eventlog\b"
        ),
    ),
    SigmaRule(
        rule_id="sx-linux-log-tampering",
        title="Linux log tampering",
        technique_id="T1070.002",
        category="defense_evasion",
        severity="high",
        pattern=re.compile(
            r"(?i)rm\s+-rf\s+/var/log|truncate\s+-s\s*0\s+/var/log|>\s*/var/log/"
        ),
    ),
    SigmaRule(
        rule_id="sx-reverse-shell",
        title="Reverse shell one-liner",
        technique_id="T1059.004",
        category="execution",
        severity="critical",
        pattern=re.compile(
            r"(?i)bash\s+-i\s+>&\s*/dev/tcp|/dev/tcp/\d{1,3}(?:\.\d{1,3}){3}"
            r"|\bnc\s+-e\b|\bncat\s+-e\b|socat\s+.*exec"
            r"|python(?:3)?\s+-c\s+['\"]import\s+socket"
        ),
    ),
    SigmaRule(
        rule_id="sx-c2-beacon",
        title="Application-layer C2 beacon pattern",
        technique_id="T1071.001",
        category="command_and_control",
        severity="high",
        pattern=re.compile(
            r"(?i)\buser-agent:\s*(?:curl|python-requests|powershell|wget)\b"
            r"|beacon(?:ing)?\s+interval|jitter\s*=\s*\d+"
        ),
    ),
)

# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------


def _as_texts(events: Iterable[Any], evidence: Iterable[Any]) -> list[tuple[str, str]]:
    return list(iter_telemetry_texts(events, evidence))


def run_sigma_pre_triage(
    events: Iterable[Any], evidence: Iterable[Any] = ()
) -> tuple[SigmaHint, ...]:
    """Match the curated rule set against normalized telemetry.

    Returns hints in a stable order (rule table order), deduplicated per rule,
    with the field paths that triggered the match. Matching is pure regex over
    already-sanitized backend fields; nothing here executes or acts.
    """

    texts = _as_texts(events, evidence)
    hints: list[SigmaHint] = []
    for rule in SIGMA_RULES:
        matched: list[str] = []
        for field_path, text in texts:
            if rule.pattern.search(text) and field_path not in matched:
                matched.append(field_path)
        if matched:
            hints.append(
                SigmaHint(
                    rule_id=rule.rule_id,
                    title=rule.title,
                    technique_id=rule.technique_id,
                    category=rule.category,
                    severity=rule.severity,
                    matched_fields=tuple(matched),
                )
            )
    return tuple(hints)


def render_sigma_hints(hints: Iterable[SigmaHint]) -> str:
    """Render a deterministic XML block describing matched rules."""

    items = list(hints)
    lines = [f'<sigma_pre_triage_hints count="{len(items)}">']
    for hint in items:
        fields = ", ".join(hint.matched_fields)
        lines.append(
            f'  <hint rule_id="{escape(hint.rule_id)}" '
            f'technique_id="{escape(hint.technique_id)}" '
            f'category="{escape(hint.category)}" '
            f'severity="{escape(hint.severity)}">'
        )
        lines.append(f"    <title>{escape(hint.title)}</title>")
        lines.append(f"    <matched_fields>{escape(fields)}</matched_fields>")
        lines.append("  </hint>")
    lines.append("</sigma_pre_triage_hints>")
    return "\n".join(lines)
