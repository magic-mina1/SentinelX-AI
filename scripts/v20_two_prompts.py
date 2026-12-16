"""v20: run two distinct MAS prompts live and save both responses."""

import os
import sys
from pathlib import Path

import httpx

BASE = "http://127.0.0.1:8000/api/v1"
OUT = Path("artifacts/quality-audit/mas_live_v20")


def _token() -> str:
    resp = httpx.post(
        f"{BASE}/auth/login",
        json={
            "email": os.environ.get("SX_EMAIL", "admin@sentinelx.local"),
            "password": os.environ.get("SX_PASSWORD", "SentinelX123!"),
        },
        timeout=30.0,
    )
    resp.raise_for_status()
    return resp.json()["access_token"]

EVENTS = [
    {
        "id": "evt-101",
        "timestamp": "2026-12-15T10:00:01Z",
        "source": "wazuh",
        "rule_id": "5710",
        "rule_level": 10,
        "description": "sshd: Failed password for root from 203.0.113.50 port 42422 ssh2",
        "src_ip": "203.0.113.50",
        "dst_ip": "10.0.0.10",
        "username": "root",
        "event_category": "authentication_failure",
        "agent_name": "web-prod-01",
    },
    {
        "id": "evt-102",
        "timestamp": "2026-12-15T10:00:08Z",
        "source": "wazuh",
        "rule_id": "5710",
        "rule_level": 10,
        "description": "sshd: Failed password for root from 203.0.113.50 port 42431 ssh2",
        "src_ip": "203.0.113.50",
        "dst_ip": "10.0.0.10",
        "username": "root",
        "event_category": "authentication_failure",
        "agent_name": "web-prod-01",
    },
    {
        "id": "evt-103",
        "timestamp": "2026-12-15T10:00:19Z",
        "source": "wazuh",
        "rule_id": "5715",
        "rule_level": 12,
        "description": "sshd: Accepted password for root from 203.0.113.50 port 42440 ssh2",
        "src_ip": "203.0.113.50",
        "dst_ip": "10.0.0.10",
        "username": "root",
        "event_category": "authentication_success",
        "agent_name": "web-prod-01",
    },
    {
        "id": "evt-104",
        "timestamp": "2026-12-15T10:02:00Z",
        "source": "wazuh",
        "rule_id": "5715",
        "rule_level": 12,
        "description": "sshd: Accepted password for root from 203.0.113.50 port 42455 ssh2",
        "src_ip": "203.0.113.50",
        "dst_ip": "10.0.0.10",
        "username": "root",
        "event_category": "authentication_success",
        "agent_name": "web-prod-01",
    },
]

PROMPTS = {
    "P1": (
        "Perform a full four-agent SOC investigation. Reconstruct the timeline, "
        "map MITRE ATT&CK techniques, assess persistence and C2 risk, provide "
        "prioritized containment."
    ),
    "P2": (
        "Summarize the blast radius and the top 3 containment priorities for this incident."
    ),
}


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    headers = {"Authorization": f"Bearer {_token()}"}
    keys = sys.argv[1:] or list(PROMPTS)
    for key in keys:
        prompt = PROMPTS[key]
        payload = {"query": prompt, "events": EVENTS, "language": "en"}
        with httpx.Client(timeout=300.0) as client:
            resp = client.post(f"{BASE}/mas/analyze", headers=headers, json=payload)
        (OUT / f"{key}.json").write_text(resp.text, encoding="utf-8")
        body = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {}
        result = body.get("result") or {}
        final = result.get("final") or result.get("agents", {}).get("lead_soc_commander") or {}
        summary = final.get("executive_summary") or final.get("summary") or ""
        print(key, resp.status_code, body.get("id"), body.get("status"), "verdict=", result.get("verdict"))
        print(key, "summary:", summary[:400])
    return 0


if __name__ == "__main__":
    sys.exit(main())
