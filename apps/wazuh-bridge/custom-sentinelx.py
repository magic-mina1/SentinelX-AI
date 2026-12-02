#!/usr/bin/env python3
"""SentinelX AI — Wazuh Custom Integration Bridge.

Reads a Wazuh alert JSON file (passed by wazuh-integrator as sys.argv[1]),
normalizes core metadata while preserving raw_payload, and posts outbound
over HTTPS to FastAPI POST /api/v1/integrations/wazuh/alerts.
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import logging
import os
from pathlib import Path
import sys
import time
from tempfile import NamedTemporaryFile
from typing import Any
from urllib import error, request
from urllib.parse import urlsplit

MAX_RETRIES = 3
BACKOFF_SECONDS = (1, 2, 4)
REQUEST_TIMEOUT_SECONDS = 10

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] sentinelx-wazuh-bridge: %(message)s",
)
logger = logging.getLogger("sentinelx.wazuh_bridge")


def compute_external_id(alert: dict[str, Any]) -> str:
    """Return Wazuh alert id or deterministic SHA-256 fallback."""
    existing_id = alert.get("id") or alert.get("external_event_id")
    if isinstance(existing_id, str) and existing_id.strip():
        return existing_id.strip()

    ts = str(alert.get("timestamp", ""))
    agent_id = str((alert.get("agent") or {}).get("id", ""))
    rule_id = str((alert.get("rule") or {}).get("id", ""))
    full_log = str(alert.get("full_log", ""))
    digest = hashlib.sha256(f"{ts}|{agent_id}|{rule_id}|{full_log}".encode("utf-8")).hexdigest()[:24]
    return f"wazuh-sha256-{digest}"


def build_ingest_payload(alert: dict[str, Any]) -> dict[str, Any]:
    """Build the FastAPI /integrations/wazuh/alerts payload preserving raw_payload."""
    rule = alert.get("rule") or {}
    agent = alert.get("agent") or {}
    data = alert.get("data") or {}
    timestamp = alert.get("timestamp") or datetime.now(timezone.utc).isoformat()

    return {
        "external_event_id": compute_external_id(alert),
        "timestamp": timestamp,
        "source": "wazuh",
        "rule": {
            "id": str(rule.get("id", "0")),
            "level": int(rule.get("level", 0)),
            "description": str(rule.get("description", "Wazuh alert")),
            "groups": list(rule.get("groups") or []),
            "mitre": rule.get("mitre"),
        },
        "agent": {
            "id": agent.get("id"),
            "name": agent.get("name"),
            "ip": agent.get("ip"),
        },
        "data": data,
        "full_log": alert.get("full_log"),
        "raw_payload": alert,
    }


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def send_alert(
    payload: dict[str, Any],
    *,
    hook_url: str,
    api_key: str,
    max_retries: int = MAX_RETRIES,
) -> tuple[int, dict[str, Any]]:
    """Send alert over HTTPS with bounded exponential backoff retries."""
    endpoint = urlsplit(hook_url)
    if endpoint.scheme != "https" and not (
        endpoint.scheme == "http" and endpoint.hostname in {"localhost", "127.0.0.1", "::1"}
    ):
        raise ValueError("The Wazuh webhook must use HTTPS outside localhost")
    opener = request.build_opener(NoRedirect())
    body = json.dumps(payload).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "X-Wazuh-API-Key": api_key,
    }

    last_error: Exception | None = None
    for attempt in range(max_retries + 1):
        req = request.Request(hook_url, data=body, headers=headers, method="POST")
        try:
            with opener.open(req, timeout=REQUEST_TIMEOUT_SECONDS) as resp:
                resp_body = resp.read().decode("utf-8")
                return resp.status, json.loads(resp_body) if resp_body else {}
        except error.HTTPError as exc:
            status = exc.code
            if (status == 429 or 500 <= status < 600) and attempt < max_retries:
                delay = BACKOFF_SECONDS[min(attempt, len(BACKOFF_SECONDS) - 1)]
                logger.warning("HTTP %s (attempt %s/%s); retrying in %ss", status, attempt + 1, max_retries, delay)
                time.sleep(delay)
                last_error = exc
                continue
            raise RuntimeError(f"Delivery failed with HTTP {status}") from exc
        except (error.URLError, TimeoutError) as exc:
            if attempt < max_retries:
                delay = BACKOFF_SECONDS[min(attempt, len(BACKOFF_SECONDS) - 1)]
                logger.warning("Network error (%s); retrying in %ss", exc, delay)
                time.sleep(delay)
                last_error = exc
                continue
            raise RuntimeError(f"Network error after {max_retries} retries: {exc}") from exc

    raise RuntimeError(f"Failed to deliver alert: {last_error}")


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        logger.error("Usage: custom-sentinelx.py <alert_json_file|--replay> [api_key] [hook_url]")
        return 1

    alert_path = argv[1]
    api_key = (argv[2] if len(argv) > 2 else None) or os.environ.get("WAZUH_INGEST_API_KEY", "")
    hook_url = (argv[3] if len(argv) > 3 else None) or os.environ.get(
        "SENTINELX_HOOK_URL", "http://localhost:8000/api/v1/integrations/wazuh/alerts"
    )

    if not api_key:
        logger.error("WAZUH_INGEST_API_KEY is required")
        return 1

    spool = Path(os.environ.get("SENTINELX_SPOOL_DIR", str(
        Path(__file__).resolve().parent / ".sentinelx-spool"
    )))
    try:
        if alert_path == "--replay":
            pending = sorted(spool.glob("*.json"))
        else:
            with open(alert_path, encoding="utf-8") as fh:
                content = json.load(fh)
            alerts = content if isinstance(content, list) else [content]
            payloads = [build_ingest_payload(alert) for alert in alerts]
            spool.mkdir(mode=0o700, parents=True, exist_ok=True)
            pending = []
            for payload in payloads:
                with NamedTemporaryFile(mode="w", encoding="utf-8", dir=spool, delete=False) as fh:
                    temporary_path = Path(fh.name)
                    json.dump(payload, fh)
                    fh.flush()
                    os.fsync(fh.fileno())
                queued_path = temporary_path.with_suffix(".json")
                temporary_path.replace(queued_path)
                pending.append(queued_path)
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        logger.error("Could not queue alerts (%s)", type(exc).__name__)
        return 1

    failed = False
    for queued_path in pending:
        try:
            payload = json.loads(queued_path.read_text(encoding="utf-8"))
            status_code, _ = send_alert(payload, hook_url=hook_url, api_key=api_key)
            queued_path.unlink(missing_ok=True)
            logger.info("Delivered queued alert -> HTTP %s", status_code)
        except FileNotFoundError:
            continue  # Another replay already delivered this file.
        except (OSError, RuntimeError, ValueError) as exc:
            logger.error("Alert retained in queue (%s)", type(exc).__name__)
            failed = True
    return int(failed)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
