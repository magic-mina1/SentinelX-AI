"""Deterministic alert-burst compression for the Log Analyst prompt.

A single noisy rule (a port scan, a password spray, a failing health check) can
drown an investigation in near-identical events. Before the LLM sees the data we
group those events and, above a configurable threshold, replace the group with
one summary that still carries **every** original ``event_id``.

Reference integrity is never weakened: compression only affects the prompt
view. The ``AgentInput`` handed to
:func:`ai.agents.log_analyst.validate_log_analyst_references` is unchanged, so
any ID the model cites is still checked against the real input.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

__all__ = [
    "DEFAULT_BURST_THRESHOLD",
    "CompressedEvent",
    "CompressionResult",
    "compress_alert_bursts",
    "event_to_mapping",
]

DEFAULT_BURST_THRESHOLD: int = 3

_GROUP_FIELDS: tuple[str, ...] = ("rule_id", "rule_description", "event_category")


def event_to_mapping(event: Any) -> dict[str, Any]:
    """Normalize an ``EventContext`` (or mapping) to a plain dict."""

    if isinstance(event, Mapping):
        return dict(event)
    if hasattr(event, "model_dump"):
        return dict(event.model_dump(mode="json"))
    return {
        key: getattr(event, key)
        for key in (
            "id",
            "occurred_at",
            "event_category",
            "rule_id",
            "rule_level",
            "rule_description",
            "agent_id",
            "agent_name",
            "src_ip",
            "dst_ip",
            "username",
        )
        if hasattr(event, key)
    }


def _category_value(event: Mapping[str, Any]) -> str:
    category = event.get("event_category")
    if category is None:
        return "null"
    return str(getattr(category, "value", category))


def _group_key(event: Mapping[str, Any]) -> tuple[str, str, str]:
    rule = str(event.get("rule_id") or event.get("rule_description") or "")
    category = _category_value(event)
    source = str(event.get("src_ip") or "")
    destination = str(event.get("dst_ip") or "")
    return (f"{rule}|{category}", source, destination)


@dataclass(frozen=True)
class CompressedEvent:
    """One prompt-visible event, either a single alert or a burst summary."""

    event_ids: tuple[str, ...]
    representative: Mapping[str, Any]
    burst_count: int = 1
    first_seen: str | None = None
    last_seen: str | None = None

    @property
    def is_burst(self) -> bool:
        return self.burst_count > 1

    @property
    def event_id(self) -> str:
        return self.event_ids[0] if self.event_ids else ""

    def as_prompt_dict(self) -> dict[str, Any]:
        payload = dict(self.representative)
        payload["event_id"] = self.event_id
        payload["event_ids"] = list(self.event_ids)
        payload["burst_count"] = self.burst_count
        if self.is_burst:
            payload["first_seen"] = self.first_seen
            payload["last_seen"] = self.last_seen
        return payload


@dataclass(frozen=True)
class CompressionResult:
    events: tuple[CompressedEvent, ...] = ()
    input_event_count: int = 0
    burst_groups: int = 0
    field_notes: tuple[str, ...] = field(default_factory=tuple)

    @property
    def compressed_event_count(self) -> int:
        return len(self.events)

    @property
    def compressed_away(self) -> int:
        return max(0, self.input_event_count - self.compressed_event_count)


def _timestamp(event: Mapping[str, Any]) -> str | None:
    value = event.get("occurred_at")
    if value is None:
        return None
    return str(value)


def compress_alert_bursts(
    events: Iterable[Any], *, burst_threshold: int = DEFAULT_BURST_THRESHOLD
) -> CompressionResult:
    """Group near-identical alerts; collapse groups larger than the threshold.

    Groups are keyed by ``(rule_id|rule_description + category, src_ip, dst_ip)``
    and emitted in first-seen order, so output is deterministic. Groups at or
    below the threshold are passed through one event at a time.
    """

    if burst_threshold < 1:
        raise ValueError("burst_threshold must be >= 1")

    normalized = [event_to_mapping(event) for event in events]
    buckets: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
    order: list[tuple[str, str, str]] = []
    for event in normalized:
        key = _group_key(event)
        if key not in buckets:
            buckets[key] = []
            order.append(key)
        buckets[key].append(event)

    compressed: list[CompressedEvent] = []
    burst_groups = 0
    for key in order:
        group = buckets[key]
        if len(group) > burst_threshold:
            burst_groups += 1
            ids = tuple(str(item.get("id", "")) for item in group)
            stamps = [stamp for stamp in (_timestamp(item) for item in group) if stamp]
            compressed.append(
                CompressedEvent(
                    event_ids=ids,
                    representative=group[0],
                    burst_count=len(group),
                    first_seen=min(stamps) if stamps else None,
                    last_seen=max(stamps) if stamps else None,
                )
            )
        else:
            for item in group:
                compressed.append(
                    CompressedEvent(
                        event_ids=(str(item.get("id", "")),),
                        representative=item,
                        burst_count=1,
                    )
                )

    return CompressionResult(
        events=tuple(compressed),
        input_event_count=len(normalized),
        burst_groups=burst_groups,
    )
