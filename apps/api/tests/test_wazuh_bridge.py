"""Tests for Wazuh bridge script payload builder and fixture ingestion."""

import importlib.util
import json
from pathlib import Path

import pytest
from httpx import AsyncClient

from app.core.config import get_settings

REPO_ROOT = Path(__file__).resolve().parents[3]
BRIDGE_PATH = REPO_ROOT / "apps" / "wazuh-bridge" / "custom-sentinelx.py"
FIXTURES_DIR = REPO_ROOT / "apps" / "wazuh-bridge" / "fixtures"

spec = importlib.util.spec_from_file_location("custom_sentinelx", BRIDGE_PATH)
assert spec and spec.loader
bridge = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bridge)


@pytest.mark.asyncio
async def test_wazuh_bridge_fixtures_ingest_cleanly(client: AsyncClient) -> None:
    headers = {"X-Wazuh-API-Key": get_settings().wazuh_ingest_api_key}

    ssh_alerts = json.loads((FIXTURES_DIR / "ssh_bruteforce.json").read_text(encoding="utf-8"))
    incident_ids = set()
    for alert in ssh_alerts:
        payload = bridge.build_ingest_payload(alert)
        res = await client.post("/api/v1/integrations/wazuh/alerts", json=payload, headers=headers)
        assert res.status_code == 201
        incident_ids.add(res.json()["incident_id"])
    # All 3 SSH brute force + success events correlate into a single incident
    assert len(incident_ids) == 1

    for fname in ("sudo_privesc.json", "c2_outbound.json", "prompt_injection.json"):
        alert = json.loads((FIXTURES_DIR / fname).read_text(encoding="utf-8"))
        payload = bridge.build_ingest_payload(alert)
        res = await client.post("/api/v1/integrations/wazuh/alerts", json=payload, headers=headers)
        assert res.status_code == 201
