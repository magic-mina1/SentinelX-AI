"""Import a real Wazuh alerts slice from the public HuggingFace dataset.

Source: kholil-lil/wazuh-alerts (738 rows; each row wraps the raw Wazuh
alert JSON in an "input" string). We keep only alerts whose rule IDs are in
TARGET_RULE_IDS, keep rule/agent/data/full_log content unmodified, and
rebase ONLY the timestamps to "now - a few seconds" so the demo shows a
live events_per_second > 0 (telemetry uses a 60-second window).

Each alert is POSTed through the real ingestion endpoint so normalization,
deduplication, correlation and notification fan-out (fan_out_incident) run.
Run with the backend up on 127.0.0.1:8000. Header X-Wazuh-API-Key must match
settings.wazuh_ingest_api_key (default dev key for local demo).
"""

import argparse
import asyncio
import os
import json
import urllib.request
from datetime import UTC, datetime, timedelta

import aiohttp

HF_URL = (
    "https://huggingface.co/datasets/kholil-lil/wazuh-alerts/resolve/main/"
    "wazuh_formatted_alerts.json"
)
TARGET_RULE_IDS = {"5710", "5715", "5712", "5711", "550", "554", "31101", "31103", "80700"}
BASE_URL = "http://127.0.0.1:8000"
WAZUH_KEY = os.environ.get("WAZUH_INGEST_API_KEY", "") or "dev-wazuh-api-key"


def load_alerts() -> list[dict]:
    raw = urllib.request.urlopen(HF_URL, timeout=120).read()
    rows = json.loads(raw)
    alerts = []
    for row in rows:
        if isinstance(row, dict) and isinstance(row.get("input"), str):
            try:
                alerts.append(json.loads(row["input"]))
            except json.JSONDecodeError:
                continue
        elif isinstance(row, dict) and "rule" in row:
            alerts.append(row)
    print(f"Parsed {len(alerts)} alerts from dataset")
    selected = [a for a in alerts if str(a.get("rule", {}).get("id")) in TARGET_RULE_IDS]
    print(f"Target-rule alerts available: {len(selected)}")
    return selected


def build_payload(alert: dict, rebased_ts: datetime) -> dict:
    payload = dict(alert)
    payload["timestamp"] = rebased_ts.isoformat()
    payload["source"] = "wazuh"
    # Source ids are placeholders ("xxx") / per-alert numeric ids; keep the
    # original id for traceability but make external_event_id unique per
    # imported alert so dedup does not collapse distinct real alerts.
    orig_id = str(alert.get("id") or "wazuh")
    payload["external_event_id"] = f"hf-wazuh-{orig_id}-{rebased_ts.timestamp():.0f}"
    if isinstance(payload.get("data"), dict):
        payload["data"] = dict(payload["data"])
    return payload


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=150)
    args = parser.parse_args()

    alerts = load_alerts()[: args.limit]
    print(f"Importing {len(alerts)} alerts with rebased timestamps...")

    now = datetime.now(UTC)
    # Spread over the last 55 seconds so EPS (60s window) is > 0 at check time.
    headers = {"X-Wazuh-API-Key": WAZUH_KEY}
    ok = dedup = errors = 0
    async with aiohttp.ClientSession(headers=headers) as session:
        for i, alert in enumerate(alerts):
            offset_seconds = 55 - (55 * i // max(1, len(alerts)))
            ts = now - timedelta(seconds=offset_seconds)
            payload = build_payload(alert, ts)
            url = f"{BASE_URL}/api/v1/integrations/wazuh/alerts"
            try:
                async with session.post(url, json=payload) as resp:
                    body = await resp.text()
                    if resp.status >= 400:
                        errors += 1
                        print(f"[{i}] {resp.status} {body[:200]}")
                    else:
                        data = json.loads(body) if body else {}
                        if data.get("deduplicated"):
                            dedup += 1
                        else:
                            ok += 1
            except Exception as exc:  # noqa: BLE001 - report and continue
                errors += 1
                print(f"[{i}] ERROR {exc}")
            if i % 25 == 0:
                print(f"  ...{i}/{len(alerts)} ok={ok} dedup={dedup} err={errors}")
    print(f"Done: ingested={ok} deduplicated={dedup} errors={errors}")


if __name__ == "__main__":
    asyncio.run(main())
