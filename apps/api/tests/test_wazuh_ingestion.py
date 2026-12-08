"""Tests for health, Wazuh ingestion, deduplication, correlation, and events/incidents APIs."""

import pytest
from app.core.config import get_settings
from httpx import AsyncClient

from tests.conftest import make_jwt


def _ssh_failed_alert(external_id: str, timestamp: str, src_ip: str = "192.0.2.25") -> dict:
    return {
        "external_event_id": external_id,
        "timestamp": timestamp,
        "rule": {
            "id": "5710",
            "level": 10,
            "description": "SSH authentication failed",
            "groups": ["syslog", "sshd", "authentication_failed"],
        },
        "agent": {"id": "001", "name": "linux-server-01", "ip": "192.0.2.10"},
        "data": {"srcip": src_ip, "srcuser": "admin"},
    }


def _ssh_success_alert(external_id: str, timestamp: str, src_ip: str = "192.0.2.25") -> dict:
    return {
        "external_event_id": external_id,
        "timestamp": timestamp,
        "rule": {
            "id": "5715",
            "level": 6,
            "description": "SSH authentication succeeded",
            "groups": ["syslog", "sshd", "authentication_success"],
        },
        "agent": {"id": "001", "name": "linux-server-01", "ip": "192.0.2.10"},
        "data": {"srcip": src_ip, "dstuser": "admin"},
    }


@pytest.mark.asyncio
async def test_health_endpoint(client: AsyncClient) -> None:
    res = await client.get("/api/v1/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["db"] == "connected"
    assert "X-Request-ID" in res.headers


@pytest.mark.asyncio
async def test_wazuh_ingest_requires_valid_api_key(client: AsyncClient) -> None:
    payload = _ssh_failed_alert("wazuh-001", "2026-12-01T09:15:22Z")
    res = await client.post("/api/v1/integrations/wazuh/alerts", json=payload)
    assert res.status_code == 401
    err = res.json()["error"]
    assert err["code"] == "UNAUTHORIZED"
    assert err["request_id"].startswith("req_")


@pytest.mark.asyncio
async def test_wazuh_ingest_deduplication_and_correlation(client: AsyncClient) -> None:
    headers = {"X-Wazuh-API-Key": get_settings().wazuh_ingest_api_key}

    # 1. First failed SSH alert -> 201 Created
    res1 = await client.post(
        "/api/v1/integrations/wazuh/alerts",
        json=_ssh_failed_alert("wazuh-101", "2026-12-01T09:15:22Z"),
        headers=headers,
    )
    assert res1.status_code == 201
    body1 = res1.json()
    assert body1["deduplicated"] is False
    incident_id = body1["incident_id"]
    assert incident_id is not None

    wrong_source = {**_ssh_failed_alert("invalid-source", "2026-12-01T09:15:22Z"), "source": "other"}
    invalid = await client.post("/api/v1/integrations/wazuh/alerts", json=wrong_source, headers=headers)
    assert invalid.status_code == 422

    # 2. Duplicate retry -> 200 OK, deduplicated: true
    res_dup = await client.post(
        "/api/v1/integrations/wazuh/alerts",
        json=_ssh_failed_alert("wazuh-101", "2026-12-01T09:15:22Z"),
        headers=headers,
    )
    assert res_dup.status_code == 200
    assert res_dup.json()["deduplicated"] is True
    assert res_dup.json()["event_id"] == body1["event_id"]

    # 3. Subsequent SSH success from same IP within window -> correlated into SAME incident
    res2 = await client.post(
        "/api/v1/integrations/wazuh/alerts",
        json=_ssh_success_alert("wazuh-102", "2026-12-01T09:16:10Z"),
        headers=headers,
    )
    assert res2.status_code == 201
    assert res2.json()["incident_id"] == incident_id

    # Verify incident detail reflects 2 correlated events and elevated risk score
    analyst_headers = {"Authorization": f"Bearer {make_jwt('analyst')}"}
    inc_res = await client.get(f"/api/v1/incidents/{incident_id}", headers=analyst_headers)
    assert inc_res.status_code == 200
    inc_data = inc_res.json()
    event_res = await client.get(f"/api/v1/events/{body1['event_id']}", headers=analyst_headers)
    assert event_res.status_code == 200
    event = event_res.json()
    assert event["normalized_payload"]["raw_payload"] == event["raw_payload"]
    assert event["normalized_payload"]["event_category"] == "authentication_failure"
    assert event["occurred_at"].endswith("Z")
    assert event["dst_ip"] is None
    assert inc_data["closed_at"] is None
    assert inc_data["event_count"] == 2
    assert inc_data["risk_score"] >= 59
    assert inc_data["severity"] in {"medium", "high", "critical"}


@pytest.mark.asyncio
async def test_bulk_ingest_rbac_and_events_query(client: AsyncClient) -> None:
    viewer_headers = {"Authorization": f"Bearer {make_jwt('viewer')}"}
    analyst_headers = {"Authorization": f"Bearer {make_jwt('analyst')}"}

    bulk_payload = {
        "events": [
            _ssh_failed_alert("bulk-1", "2026-12-01T10:00:00Z", src_ip="198.51.100.7"),
            _ssh_failed_alert("bulk-1", "2026-12-01T10:00:00Z", src_ip="198.51.100.7"),
            _ssh_failed_alert("bulk-2", "2026-12-01T10:01:00Z", src_ip="198.51.100.7"),
        ]
    }

    # Viewer cannot bulk ingest
    res_forbidden = await client.post("/api/v1/events/bulk", json=bulk_payload, headers=viewer_headers)
    assert res_forbidden.status_code == 403

    # Analyst can bulk ingest
    res_ok = await client.post("/api/v1/events/bulk", json=bulk_payload, headers=analyst_headers)
    assert res_ok.status_code == 200
    body = res_ok.json()
    assert body["ingested_count"] == 2
    assert body["deduplicated_count"] == 1
    assert len(body["incident_ids"]) == 1

    # Viewer can read events with filter
    list_res = await client.get(
        "/api/v1/events",
        params={"src_ip": "198.51.100.7"},
        headers=viewer_headers,
    )
    assert list_res.status_code == 200
    assert list_res.json()["total"] == 2
