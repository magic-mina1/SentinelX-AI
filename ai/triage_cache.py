"""Bounded, thread-safe TTL cache for Log Analyst triage responses.

Repeated investigations of the same *shape* of telemetry (same rules, same
categories, same indicator mix) are common — a noisy scanner hitting the same
detections every few minutes, for example. Re-running the LLM for those is slow
and costs money. This cache memoizes the validated response for a short TTL.

Design constraints:

* **Offline and stdlib-only.** ``threading`` + ``collections`` only.
* **Deterministic, privacy-preserving keys.** The SHA-256 fingerprint covers
  normalized rule/category/level patterns, event/evidence counts, IOC *type
  counts* and Sigma rule ids — never raw usernames, IPs, payloads or UUIDs.
* **Bounded.** LRU eviction once ``max_entries`` is reached; entries expire
  after ``ttl_seconds``.
* **Reference-safe.** A cached response contains the *previous* incident's IDs.
  :meth:`TriageResponseCache.rebind` maps them onto the current input by
  position and refuses to return anything that cannot be rebound, so
  ``validate_log_analyst_references`` still has the final say.
* **Off by default.** ``LogAnalystAgent(cache=None)`` keeps the historical
  one-invoke-per-attempt behaviour that existing tests assert.
"""
from __future__ import annotations

from collections import OrderedDict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
import hashlib
import json
import threading
import time
from typing import Any, Callable

__all__ = [
    "DEFAULT_CACHE_MAX_ENTRIES",
    "DEFAULT_CACHE_TTL_SECONDS",
    "CacheStats",
    "TriageCacheEntry",
    "TriageResponseCache",
    "build_cache_key",
]

DEFAULT_CACHE_TTL_SECONDS: int = 600
DEFAULT_CACHE_MAX_ENTRIES: int = 256


def _as_mapping(value: Any) -> Mapping[str, Any]:
    if isinstance(value, Mapping):
        return value
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    return {}


def _category(value: Any) -> str:
    if value is None:
        return "null"
    return str(getattr(value, "value", value))


def _event_signature(event: Any) -> tuple[str, str, str]:
    data = _as_mapping(event)
    return (
        str(data.get("rule_id") or ""),
        _category(data.get("event_category")),
        str(data.get("rule_level") or ""),
    )


def _sigma_signature(hints: Iterable[Any]) -> list[str]:
    ids: list[str] = []
    for hint in hints:
        rule_id = getattr(hint, "rule_id", None)
        if rule_id is None and isinstance(hint, Mapping):
            rule_id = hint.get("rule_id")
        if rule_id:
            ids.append(str(rule_id))
    return sorted(set(ids))


def build_cache_key(
    agent_input: Any,
    *,
    ioc_type_counts: Mapping[str, int] | None = None,
    sigma_hints: Iterable[Any] = (),
    prompt_version: str = "",
) -> str:
    """Return a stable SHA-256 fingerprint of the investigation's shape.

    Deliberately excludes usernames, IP addresses, raw payloads and IDs.
    """

    events = list(_as_mapping(agent_input).get("events") or getattr(agent_input, "events", []) or [])
    evidence = list(
        _as_mapping(agent_input).get("evidence") or getattr(agent_input, "evidence", []) or []
    )
    payload = {
        "prompt_version": prompt_version,
        "event_count": len(events),
        "evidence_count": len(evidence),
        "events": [list(_event_signature(event)) for event in events],
        "evidence_types": sorted(
            str(_as_mapping(item).get("evidence_type") or "") for item in evidence
        ),
        "ioc_type_counts": {
            str(key): int(value) for key, value in sorted((ioc_type_counts or {}).items())
        },
        "sigma_rules": _sigma_signature(sigma_hints),
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class TriageCacheEntry:
    output: dict[str, Any]
    event_ids: tuple[str, ...]
    evidence_ids: tuple[str, ...]
    stored_at: float


@dataclass
class CacheStats:
    hits: int = 0
    misses: int = 0
    evictions: int = 0
    expirations: int = 0

    def as_dict(self) -> dict[str, int]:
        return {
            "hits": self.hits,
            "misses": self.misses,
            "evictions": self.evictions,
            "expirations": self.expirations,
        }


class TriageResponseCache:
    """Thread-safe LRU + TTL cache of validated Log Analyst outputs."""

    def __init__(
        self,
        *,
        ttl_seconds: int = DEFAULT_CACHE_TTL_SECONDS,
        max_entries: int = DEFAULT_CACHE_MAX_ENTRIES,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if ttl_seconds <= 0:
            raise ValueError("ttl_seconds must be > 0")
        if max_entries <= 0:
            raise ValueError("max_entries must be > 0")
        self.ttl_seconds = ttl_seconds
        self.max_entries = max_entries
        self._clock = clock
        self._entries: OrderedDict[str, TriageCacheEntry] = OrderedDict()
        self._lock = threading.Lock()
        self.stats = CacheStats()

    def __len__(self) -> int:
        with self._lock:
            self._purge_expired_locked()
            return len(self._entries)

    # -- internals ---------------------------------------------------------

    def _purge_expired_locked(self) -> None:
        now = self._clock()
        expired = [
            key
            for key, entry in self._entries.items()
            if now - entry.stored_at >= self.ttl_seconds
        ]
        for key in expired:
            del self._entries[key]
            self.stats.expirations += 1

    # -- public API --------------------------------------------------------

    def get(self, key: str) -> TriageCacheEntry | None:
        """Return a deep copy of a live entry (and mark it recently used)."""

        with self._lock:
            self._purge_expired_locked()
            entry = self._entries.get(key)
            if entry is None:
                self.stats.misses += 1
                return None
            self._entries.move_to_end(key)
            self.stats.hits += 1
            return TriageCacheEntry(
                output=json.loads(json.dumps(entry.output)),
                event_ids=entry.event_ids,
                evidence_ids=entry.evidence_ids,
                stored_at=entry.stored_at,
            )

    def set(
        self,
        key: str,
        output: Any,
        *,
        event_ids: Iterable[str] = (),
        evidence_ids: Iterable[str] = (),
    ) -> None:
        """Store an output (mapping or model), evicting the LRU entry if needed."""

        if hasattr(output, "model_dump"):
            payload = output.model_dump(mode="json")
        else:
            payload = json.loads(json.dumps(dict(output)))
        entry = TriageCacheEntry(
            output=payload,
            event_ids=tuple(str(value) for value in event_ids),
            evidence_ids=tuple(str(value) for value in evidence_ids),
            stored_at=self._clock(),
        )
        with self._lock:
            self._purge_expired_locked()
            if key in self._entries:
                self._entries.move_to_end(key)
            self._entries[key] = entry
            while len(self._entries) > self.max_entries:
                self._entries.popitem(last=False)
                self.stats.evictions += 1

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()

    def rebind(self, entry: TriageCacheEntry, agent_input: Any) -> dict[str, Any] | None:
        """Map a cached output's IDs onto the current input by position.

        Returns a new output dict, or ``None`` when the input shape no longer
        matches (different counts), which the caller treats as a cache miss.
        """

        data = _as_mapping(agent_input)
        current_events = [
            str(_as_mapping(event).get("id", "")) for event in data.get("events") or []
        ]
        current_evidence = [
            str(_as_mapping(item).get("id", "")) for item in data.get("evidence") or []
        ]
        if len(current_events) != len(entry.event_ids):
            return None
        if len(current_evidence) != len(entry.evidence_ids):
            return None

        event_map = dict(zip(entry.event_ids, current_events))
        evidence_map = dict(zip(entry.evidence_ids, current_evidence))

        rebound = json.loads(json.dumps(entry.output))
        classifications = rebound.get("event_classifications") or []
        for classification in classifications:
            old_event = classification.get("event_id")
            new_event = event_map.get(old_event)
            if new_event is None:
                return None
            classification["event_id"] = new_event
            new_evidence: list[str] = []
            for old_evidence in classification.get("evidence_ids") or []:
                mapped = evidence_map.get(old_evidence)
                if mapped is None:
                    return None
                new_evidence.append(mapped)
            classification["evidence_ids"] = new_evidence
        return rebound
