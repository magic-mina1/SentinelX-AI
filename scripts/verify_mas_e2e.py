"""End-to-end verification of the four-agent MAS endpoint.

Runs the REAL FastAPI app (real routing, JWT auth, RBAC, MasService, Anthropic
client HTTP layer, pipeline validation, ORM persistence) against a synthetic
temporary SQLite database. The only substituted component is the paid external
provider: ``AnthropicClient`` is injected with an ``httpx.MockTransport`` that
speaks the Anthropic Messages API wire format.

This proves everything under our control works end-to-end. It does NOT prove
provider billing/quota, which can only be proven with a funded API key.

Usage:
    .\\.venv\\Scripts\\python.exe -X utf8 scripts/verify_mas_e2e.py
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "apps" / "api"))

EVENT_IDS = ["evt-mas-001", "evt-mas-002", "evt-mas-003"]

PAYLOADS = {
    "telemetry_forensics": {
        "agent": "telemetry_forensics",
        "summary": "Repeated failed SSH logins followed by a successful login from an external address.",
        "key_findings": ["Three failed logins for svc-backup from 203.0.113.77."],
        "timeline": [
            {
                "time": "2026-12-16T10:00:00Z",
                "event_ids": ["evt-mas-001", "evt-mas-002"],
                "description": "Burst of authentication failures.",
            }
        ],
        "indicators": ["203.0.113.77", "svc-backup"],
        "cited_event_ids": ["evt-mas-001", "evt-mas-002"],
    },
    "threat_intel_mitre": {
        "agent": "threat_intel_mitre",
        "summary": "Authentication burst maps to credential access techniques.",
        "techniques": [
            {
                "technique_id": "T1110",
                "technique_name": "Brute Force",
                "tactic": "Credential Access",
                "evidence_event_ids": ["evt-mas-001", "evt-mas-002"],
                "rationale": "Repeated failed logins from a single external source.",
            }
        ],
        "cited_event_ids": ["evt-mas-001"],
    },
    "offensive_pentest": {
        "agent": "offensive_pentest",
        "summary": "Emulate password spraying against the exposed SSH service to validate detection.",
        "attack_paths": ["External attacker sprays credentials against SSH, then pivots internally."],
        "validation_tests": [
            {
                "name": "Detection replay",
                "description": "Replay the failed-login burst against the SIEM rule set.",
                "event_ids": ["evt-mas-003"],
            }
        ],
        "risk_rating": "high",
        "cited_event_ids": ["evt-mas-003"],
    },
    "lead_soc_commander": {
        "agent": "lead_soc_commander",
        "summary": "Likely credential compromise; contain the account and block the source address.",
        "verdict": "likely_compromise",
        "severity": "high",
        "prioritized_actions": [
            {
                "action_type": "contain_host",
                "priority": "immediate",
                "description": "Disable svc-backup and block 203.0.113.77 after analyst approval.",
                "requires_approval": True,
                "event_ids": ["evt-mas-001", "evt-mas-002"],
            }
        ],
        "cited_event_ids": ["evt-mas-001", "evt-mas-002", "evt-mas-003"],
        "confidence": 0.82,
    },
}


def build_mock_transport(httpx_module):
    """Return (transport, recorder) emulating POST /v1/messages."""
    import httpx

    calls: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        system = body.get("system", "")
        match = re.search(r'"agent":\s*"([a-z_]+)"', system)
        role = match.group(1) if match else "unknown"
        calls.append(
            {
                "path": request.url.path,
                "role": role,
                "model": body.get("model"),
                "has_api_key_header": bool(request.headers.get("x-api-key")),
                "anthropic_version": request.headers.get("anthropic-version"),
                "wrapped_untrusted": "<untrusted_telemetry>" in body["messages"][0]["content"],
            }
        )
        payload = PAYLOADS.get(role)
        if payload is None:
            return httpx.Response(400, json={"error": {"message": f"unexpected role {role}"}})
        return httpx.Response(
            200,
            json={
                "id": f"msg_mock_{role}",
                "type": "message",
                "role": "assistant",
                "model": body.get("model"),
                "content": [{"type": "text", "text": json.dumps(payload)}],
                "stop_reason": "end_turn",
                "usage": {"input_tokens": 512, "output_tokens": 256},
            },
        )

    return httpx.MockTransport(handler), calls


async def main() -> int:
    tmp_dir = Path(tempfile.gettempdir()) / "opencode"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    db_path = tmp_dir / f"mas_e2e_{int(time.time())}.db"
    db_url = "sqlite+aiosqlite:///" + db_path.as_posix()

    os.environ.update(
        {
            "APP_ENV": "test",
            "DATABASE_URL": db_url,
            "RATE_LIMIT_ENABLED": "false",
            "ANTHROPIC_API_KEY": "sk-e2e-mock-transport",
            "ANTHROPIC_BASE_URL": "https://api.anthropic.com",
            "ANTHROPIC_MODEL": "claude-sonnet-4-6",
            "INVESTIGATION_AGENT_REGISTRY": "",
        }
    )

    import httpx

    from ai.mas.client import AnthropicClient
    from app.api.v1 import mas as mas_module
    from app.main import app

    transport, calls = build_mock_transport(httpx)
    mock_client = AnthropicClient(
        api_key="sk-e2e-mock-transport",
        base_url="https://api.anthropic.com",
        timeout_seconds=10,
        max_retries=0,
        transport=transport,
    )
    app.dependency_overrides[mas_module._get_client_or_none] = lambda: mock_client

    evidence: dict = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "database": db_path.as_posix(),
        "steps": [],
        "ok": False,
    }

    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            login = await client.post(
                "/api/v1/auth/login",
                json={"email": "admin@sentinelx.local", "password": "SentinelX123!"},
            )
            evidence["steps"].append({"step": "login", "status": login.status_code})
            if login.status_code != 200:
                evidence["error"] = login.text[:400]
                _write(evidence, db_path)
                return 1
            token = login.json()["access_token"]
            headers = {"Authorization": f"Bearer {token}"}

            status_resp = await client.get("/api/v1/mas/status", headers=headers)
            evidence["steps"].append(
                {"step": "mas/status", "status": status_resp.status_code, "body": status_resp.json()}
            )

            analyze = await client.post(
                "/api/v1/mas/analyze",
                headers=headers,
                json={
                    "query": "Investigate repeated SSH failures followed by a successful login.",
                    "events": [
                        {
                            "id": EVENT_IDS[0],
                            "timestamp": "2026-12-16T09:58:00Z",
                            "source": "wazuh",
                            "rule_id": "5710",
                            "rule_level": 5,
                            "description": "sshd: Attempt to login using a non-existent user",
                            "src_ip": "203.0.113.77",
                        },
                        {
                            "id": EVENT_IDS[1],
                            "timestamp": "2026-12-16T09:59:00Z",
                            "source": "wazuh",
                            "rule_id": "5710",
                            "rule_level": 5,
                            "description": "sshd: brute force attempt on svc-backup",
                            "src_ip": "203.0.113.77",
                        },
                        {
                            "id": EVENT_IDS[2],
                            "timestamp": "2026-12-16T10:00:00Z",
                            "source": "wazuh",
                            "rule_id": "5715",
                            "rule_level": 10,
                            "description": "sshd: authentication success for svc-backup",
                            "src_ip": "203.0.113.77",
                        },
                    ],
                },
            )
            body = analyze.json() if analyze.content else {}
            result = body.get("result") or {}
            evidence["steps"].append(
                {
                    "step": "mas/analyze",
                    "status": analyze.status_code,
                    "verdict": result.get("verdict"),
                    "severity": result.get("severity"),
                    "agents": list((result.get("agents") or {}).keys()),
                    "cited_event_ids": result.get("cited_event_ids"),
                    "provider": result.get("provider"),
                    "model": result.get("model"),
                    "usage": result.get("usage"),
                    "prioritized_actions": len(result.get("prioritized_actions") or []),
                    "language": result.get("language"),
                }
            )

            runs = await client.get("/api/v1/mas/runs", headers=headers)
            runs_body = runs.json()
            evidence["steps"].append(
                {
                    "step": "mas/runs",
                    "status": runs.status_code,
                    "count": len(runs_body.get("runs", runs_body.get("items", [])) or []),
                }
            )

            notifs = await client.get("/api/v1/notifications", headers=headers)
            evidence["steps"].append(
                {
                    "step": "notifications",
                    "status": notifs.status_code,
                    "body_keys": sorted(notifs.json().keys()) if notifs.content else [],
                }
            )

            evidence["outbound_calls"] = calls

            ok = (
                analyze.status_code == 200
                and result.get("verdict") == "likely_compromise"
                and result.get("severity") == "high"
                and sorted((result.get("agents") or {}).keys())
                == [
                    "lead_soc_commander",
                    "offensive_pentest",
                    "telemetry_forensics",
                    "threat_intel_mitre",
                ]
                and set(result.get("cited_event_ids") or []) <= set(EVENT_IDS)
                and result.get("provider") == "anthropic"
                and len(calls) == 4
                and all(c["has_api_key_header"] and c["wrapped_untrusted"] for c in calls)
                and status_resp.status_code == 200
            )
            evidence["ok"] = bool(ok)
            evidence["assertions"] = {
                "analyze_200": analyze.status_code == 200,
                "verdict_likely_compromise": result.get("verdict") == "likely_compromise",
                "severity_high": result.get("severity") == "high",
                "four_agents": len(result.get("agents") or {}) == 4,
                "citations_subset_of_input": set(result.get("cited_event_ids") or []) <= set(EVENT_IDS),
                "provider_anthropic": result.get("provider") == "anthropic",
                "four_provider_calls": len(calls) == 4,
                "auth_header_sent": all(c["has_api_key_header"] for c in calls),
                "untrusted_wrapping": all(c["wrapped_untrusted"] for c in calls),
            }

    app.dependency_overrides.clear()

    with sqlite3.connect(db_path) as conn:
        evidence["db_rows"] = {
            table: conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            for table in ("mas_runs", "notifications")
        }

    _write(evidence, db_path)
    return 0 if evidence["ok"] else 1


def _write(evidence: dict, db_path: Path) -> None:
    out = ROOT / "artifacts" / "quality-audit" / "mas_e2e_evidence.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(evidence, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in evidence.items() if k != "steps"}, indent=2)[:2500])
    for step in evidence.get("steps", []):
        print("STEP", json.dumps(step, ensure_ascii=False)[:300])
    print("EVIDENCE_FILE", out)
    print("DB_FILE", db_path.as_posix())
    print("OK", evidence.get("ok"))


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
