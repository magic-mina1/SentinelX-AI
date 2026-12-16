"""Deterministic IOC and artifact extraction for SOC pre-triage.

Standard library only. This module runs before the LLM on every investigation,
so it must be fast, offline, and side-effect free. It never echoes arbitrary
attacker-controlled text into the trusted prompt: only structured indicators
and fixed artifact labels are returned.
"""

from __future__ import annotations

import ipaddress
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any
from xml.sax.saxutils import escape

__all__ = [
    "IOCBundle",
    "extract_iocs_from_events",
    "iter_telemetry_texts",
    "render_extracted_indicators",
]

# ---------------------------------------------------------------------------
# Patterns
# ---------------------------------------------------------------------------

_IPV4_RE = re.compile(r"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?::\d{1,5})?(?![\w.])")
_IPV6_MAPPED_RE = re.compile(r"(?i)(?<![\w:])::ffff:(?:\d{1,3}\.){3}\d{1,3}(?![\w.])")
_IPV6_BRACKET_RE = re.compile(r"\[([0-9A-Fa-f:.]{2,45})\](?::\d{1,5})?")
_IPV6_BARE_RE = re.compile(r"(?<![\w:])(?:[0-9A-Fa-f]{0,4}:){2,7}[0-9A-Fa-f]{0,4}(?![\w:])")

_DOMAIN_RE = re.compile(
    r"(?<![\w.-])(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,63}(?![\w.-])"
)
_URL_RE = re.compile(r"\b(?:https?|ftp)://[^\s<>'\"\)\]]+", re.IGNORECASE)

_SHA256_RE = re.compile(r"(?<![0-9A-Fa-f])[0-9A-Fa-f]{64}(?![0-9A-Fa-f])")
_SHA1_RE = re.compile(r"(?<![0-9A-Fa-f])[0-9A-Fa-f]{40}(?![0-9A-Fa-f])")
_MD5_RE = re.compile(r"(?<![0-9A-Fa-f])[0-9A-Fa-f]{32}(?![0-9A-Fa-f])")
_CVE_RE = re.compile(r"\bCVE-\d{4}-\d{4,}\b", re.IGNORECASE)

_WINDOWS_EVENT_IDS = frozenset(
    {
        "1102",
        "4104",
        "4624",
        "4625",
        "4648",
        "4688",
        "4697",
        "4698",
        "4720",
        "4732",
        "4768",
        "4769",
        "4776",
        "7045",
    }
)
_WINDOWS_EVENT_ID_RE = re.compile(
    r"(?i)\b(?:event(?:\s*id)?|eventid|win(?:dows)?[_\s-]*event[_\s-]*id)"
    r"\s*[:=]\s*[\"']?(1102|4104|4624|4625|4648|4688|4697|4698|4720|4732|4768|4769|4776|7045)\b"
)

_VERSION_PREFIX_RE = re.compile(r"(?i)(?:\bversion|\bver|\bbuild|\brelease|\bv)\s*[:=#-]?\s*$")

_BLOCKED_EXTENSIONS = frozenset(
    {
        ".exe",
        ".ps1",
        ".dll",
        ".json",
        ".py",
        ".bat",
        ".cmd",
        ".sh",
        ".js",
        ".vbs",
        ".jar",
        ".msi",
        ".txt",
        ".log",
        ".csv",
        ".xml",
        ".yml",
        ".yaml",
        ".zip",
        ".rar",
        ".7z",
        ".tar",
        ".gz",
        ".pdf",
        ".doc",
        ".docx",
        ".xls",
        ".xlsx",
        ".ppt",
        ".pptx",
        ".jpg",
        ".jpeg",
        ".png",
        ".gif",
        ".svg",
        ".ico",
        ".bin",
        ".dat",
        ".db",
        ".sql",
        ".html",
        ".htm",
        ".css",
        ".map",
        ".lock",
    }
)
_BLOCKED_TLDS = frozenset({".local", ".internal", ".lan", ".localhost", ".home.arpa", ".corp", ".intranet"})

# Fixed labels keep attacker-controlled command text out of the prompt.
_ARTIFACT_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "encoded_powershell",
        re.compile(
            r"(?i)(?:powershell|pwsh)(?:\.exe)?\s+(?:-\w+\s+)*-e(?:nc(?:odedcommand)?)?\b"
            r"|frombase64string|invoke-expression|\biex\b"
        ),
    ),
    (
        "lolbin",
        re.compile(r"(?i)certutil\s+-urlcache|\bmshta\b|\brundll32\b|\bregsvr32\b|\bbitsadmin\b"),
    ),
    (
        "lsass_dump",
        re.compile(r"(?i)\blsass\b|mimikatz|sekurlsa|procdump"),
    ),
    (
        "sam_or_shadow_dump",
        re.compile(r"(?i)/etc/shadow|reg\s+save\s+hklm\\sam|hklm\\sam"),
    ),
    (
        "service_install",
        re.compile(r"(?i)\b7045\b|sc(?:\.exe)?\s+create|new-service"),
    ),
    (
        "scheduled_task",
        re.compile(r"(?i)\b4698\b|schtasks|register-scheduledtask"),
    ),
    (
        "privilege_escalation",
        re.compile(r"(?i)\bsudo\b|\bsuid\b|chmod\s+\+s|-rws"),
    ),
    (
        "log_clearing",
        re.compile(r"(?i)\b1102\b|wevtutil\s+cl|clear-eventlog|rm\s+-rf\s+/var/log"),
    ),
    (
        "reverse_shell",
        re.compile(
            r"(?i)bash\s+-i\s+>&\s*/dev/tcp|\bnc\s+-e\b|\bncat\s+-e\b"
            r"|python(?:3)?\s+-c\s+['\"]import\s+socket|socat\s+.*exec"
        ),
    ),
)

_IP_FIELDS = (
    "rule_description",
    "username",
    "src_ip",
    "dst_ip",
    "agent_name",
    "raw_payload",
    "full_log",
    "artifact_data",
    "rule_id",
)
_EVIDENCE_FIELDS = ("description", "artifact_data")


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class IOCBundle:
    public_ips: tuple[str, ...] = ()
    private_or_reserved_ips: tuple[str, ...] = ()
    domains: tuple[str, ...] = ()
    urls: tuple[str, ...] = ()
    md5: tuple[str, ...] = ()
    sha1: tuple[str, ...] = ()
    sha256: tuple[str, ...] = ()
    cves: tuple[str, ...] = ()
    windows_event_ids: tuple[str, ...] = ()
    suspicious_artifacts: tuple[str, ...] = ()

    @property
    def total_count(self) -> int:
        return sum(
            len(value)
            for value in (
                self.public_ips,
                self.private_or_reserved_ips,
                self.domains,
                self.urls,
                self.md5,
                self.sha1,
                self.sha256,
                self.cves,
                self.windows_event_ids,
                self.suspicious_artifacts,
            )
        )

    def type_counts(self) -> dict[str, int]:
        """Counts only (never values) for cache fingerprints and metrics."""

        return {
            "public_ips": len(self.public_ips),
            "private_or_reserved_ips": len(self.private_or_reserved_ips),
            "domains": len(self.domains),
            "urls": len(self.urls),
            "md5": len(self.md5),
            "sha1": len(self.sha1),
            "sha256": len(self.sha256),
            "cves": len(self.cves),
            "windows_event_ids": len(self.windows_event_ids),
            "suspicious_artifacts": len(self.suspicious_artifacts),
        }


# ---------------------------------------------------------------------------
# Text iteration
# ---------------------------------------------------------------------------


def _as_mapping(value: Any) -> Mapping[str, Any]:
    if isinstance(value, Mapping):
        return value
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    return {}


def _flatten(prefix: str, value: Any, out: list[tuple[str, str]]) -> None:
    if isinstance(value, Mapping):
        for key, item in value.items():
            _flatten(f"{prefix}.{key}", item, out)
    elif isinstance(value, (list, tuple, set)):
        for item in value:
            _flatten(prefix, item, out)
    elif value is not None:
        out.append((prefix, str(value)))


def iter_telemetry_texts(events: Iterable[Any], evidence: Iterable[Any] = ()) -> Iterable[tuple[str, str]]:
    """Yield ``(field_path, text)`` for deterministic scanning.

    Timestamps and identifiers are deliberately excluded so version numbers and
    ISO-8601 clock values are not mistaken for indicators.
    """

    for event in events:
        data = _as_mapping(event)
        event_id = str(data.get("id", "?"))
        for key in _IP_FIELDS:
            if key in data and data[key] is not None:
                out: list[tuple[str, str]] = []
                _flatten(f"event[{event_id}].{key}", data[key], out)
                yield from out

    for item in evidence:
        data = _as_mapping(item)
        evidence_id = str(data.get("id", "?"))
        for key in _EVIDENCE_FIELDS:
            if key in data and data[key] is not None:
                out = []
                _flatten(f"evidence[{evidence_id}].{key}", data[key], out)
                yield from out


# ---------------------------------------------------------------------------
# Extraction helpers
# ---------------------------------------------------------------------------


def _add(bucket: list[str], seen: set[str], value: str) -> None:
    if value and value not in seen:
        seen.add(value)
        bucket.append(value)


def _looks_like_version(text: str, start: int) -> bool:
    return bool(_VERSION_PREFIX_RE.search(text[max(0, start - 24) : start]))


def _classify_ip(candidate: str) -> tuple[str, bool] | None:
    try:
        address = ipaddress.ip_address(candidate)
    except ValueError:
        return None
    check = address
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None:
        check = address.ipv4_mapped
    return str(address), bool(check.is_global)


def _valid_domain(candidate: str) -> bool:
    host = candidate.rstrip(".").casefold()
    if not host or len(host) > 253 or ".." in host:
        return False
    if any(host.endswith(tld) for tld in _BLOCKED_TLDS):
        return False
    if any(host.endswith(ext) for ext in _BLOCKED_EXTENSIONS):
        return False
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        return False
    for label in host.split("."):
        if not label or len(label) > 63:
            return False
        if label.startswith("-") or label.endswith("-"):
            return False
        if not re.fullmatch(r"[a-z0-9-]+", label):
            return False
    return True


def _extract_from_text(
    text: str,
    *,
    public_ips: list[str],
    private_ips: list[str],
    seen_public: set[str],
    seen_private: set[str],
    domains: list[str],
    seen_domains: set[str],
    urls: list[str],
    seen_urls: set[str],
    md5: list[str],
    sha1: list[str],
    sha256: list[str],
    seen_md5: set[str],
    seen_sha1: set[str],
    seen_sha256: set[str],
    cves: list[str],
    seen_cves: set[str],
    windows_event_ids: list[str],
    seen_windows: set[str],
    artifacts: list[str],
    seen_artifacts: set[str],
) -> None:
    for match in _IPV6_MAPPED_RE.finditer(text):
        _collect_ip(match.group(0), public_ips, private_ips, seen_public, seen_private)
    for match in _IPV6_BRACKET_RE.finditer(text):
        _collect_ip(match.group(1), public_ips, private_ips, seen_public, seen_private)
    for match in _IPV6_BARE_RE.finditer(text):
        if "." in match.group(0):
            continue
        _collect_ip(match.group(0), public_ips, private_ips, seen_public, seen_private)

    for match in _IPV4_RE.finditer(text):
        if _looks_like_version(text, match.start()):
            continue
        candidate = match.group(0)
        if candidate.count(":") == 1:
            candidate = candidate.split(":", 1)[0]
        _collect_ip(candidate, public_ips, private_ips, seen_public, seen_private)

    for match in _URL_RE.finditer(text):
        candidate = match.group(0).rstrip(".,;:!?")
        if candidate and candidate.lower() not in seen_urls:
            seen_urls.add(candidate.lower())
            urls.append(candidate)

    for match in _DOMAIN_RE.finditer(text):
        candidate = match.group(0).rstrip(".").casefold()
        if _valid_domain(candidate):
            _add(domains, seen_domains, candidate)

    for pattern, bucket, seen in (
        (_SHA256_RE, sha256, seen_sha256),
        (_SHA1_RE, sha1, seen_sha1),
        (_MD5_RE, md5, seen_md5),
    ):
        for match in pattern.finditer(text):
            _add(bucket, seen, match.group(0).casefold())

    for match in _CVE_RE.finditer(text):
        _add(cves, seen_cves, match.group(0).upper())

    for match in _WINDOWS_EVENT_ID_RE.finditer(text):
        _add(windows_event_ids, seen_windows, match.group(1))
    stripped = text.strip()
    if stripped in _WINDOWS_EVENT_IDS:
        _add(windows_event_ids, seen_windows, stripped)

    for label, pattern in _ARTIFACT_PATTERNS:
        if pattern.search(text):
            _add(artifacts, seen_artifacts, label)


def _collect_ip(
    candidate: str,
    public_ips: list[str],
    private_ips: list[str],
    seen_public: set[str],
    seen_private: set[str],
) -> None:
    classified = _classify_ip(candidate)
    if classified is None:
        return
    normalized, is_global = classified
    if is_global:
        _add(public_ips, seen_public, normalized)
    else:
        _add(private_ips, seen_private, normalized)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def extract_iocs_from_events(events: Iterable[Any], evidence: Iterable[Any] = ()) -> IOCBundle:
    """Extract deterministic indicators from normalized events and evidence."""

    public_ips: list[str] = []
    private_ips: list[str] = []
    domains: list[str] = []
    urls: list[str] = []
    md5: list[str] = []
    sha1: list[str] = []
    sha256: list[str] = []
    cves: list[str] = []
    windows_event_ids: list[str] = []
    artifacts: list[str] = []

    seen_public: set[str] = set()
    seen_private: set[str] = set()
    seen_domains: set[str] = set()
    seen_urls: set[str] = set()
    seen_md5: set[str] = set()
    seen_sha1: set[str] = set()
    seen_sha256: set[str] = set()
    seen_cves: set[str] = set()
    seen_windows: set[str] = set()
    seen_artifacts: set[str] = set()

    for _field, text in iter_telemetry_texts(events, evidence):
        _extract_from_text(
            text,
            public_ips=public_ips,
            private_ips=private_ips,
            seen_public=seen_public,
            seen_private=seen_private,
            domains=domains,
            seen_domains=seen_domains,
            urls=urls,
            seen_urls=seen_urls,
            md5=md5,
            sha1=sha1,
            sha256=sha256,
            seen_md5=seen_md5,
            seen_sha1=seen_sha1,
            seen_sha256=seen_sha256,
            cves=cves,
            seen_cves=seen_cves,
            windows_event_ids=windows_event_ids,
            seen_windows=seen_windows,
            artifacts=artifacts,
            seen_artifacts=seen_artifacts,
        )

    return IOCBundle(
        public_ips=tuple(public_ips),
        private_or_reserved_ips=tuple(private_ips),
        domains=tuple(domains),
        urls=tuple(urls),
        md5=tuple(md5),
        sha1=tuple(sha1),
        sha256=tuple(sha256),
        cves=tuple(cves),
        windows_event_ids=tuple(windows_event_ids),
        suspicious_artifacts=tuple(artifacts),
    )


def _section(name: str, values: Iterable[str], tag: str) -> list[str]:
    items = list(values)
    lines = [f'  <{name} count="{len(items)}">']
    for value in items:
        lines.append(f"    <{tag}>{escape(value)}</{tag}>")
    lines.append(f"  </{name}>")
    return lines


def render_extracted_indicators(iocs: IOCBundle) -> str:
    """Render a compact, deterministic XML block for the LLM prompt."""

    lines = [f'<extracted_indicators total="{iocs.total_count}">']
    lines.extend(_section("public_ips", iocs.public_ips, "ip"))
    lines.extend(_section("private_or_reserved_ips", iocs.private_or_reserved_ips, "ip"))
    lines.extend(_section("domains", iocs.domains, "domain"))
    lines.extend(_section("urls", iocs.urls, "url"))
    lines.extend(_section("md5", iocs.md5, "hash"))
    lines.extend(_section("sha1", iocs.sha1, "hash"))
    lines.extend(_section("sha256", iocs.sha256, "hash"))
    lines.extend(_section("cves", iocs.cves, "cve"))
    lines.extend(_section("windows_event_ids", iocs.windows_event_ids, "event_id"))
    lines.extend(_section("suspicious_artifacts", iocs.suspicious_artifacts, "artifact"))
    lines.append("</extracted_indicators>")
    return "\n".join(lines)
