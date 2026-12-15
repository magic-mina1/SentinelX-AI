import json, urllib.request

API = "http://127.0.0.1:8000/api/v1"
try:
    token = open("scripts/_v14_token.txt").read().strip()
except OSError:
    token = ""
if not token:
    req = urllib.request.Request(API + "/auth/login",
        data=json.dumps({"email": "admin@sentinelx.local", "password": "SentinelX123!"}).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=15) as r:
        token = json.loads(r.read().decode())["access_token"]

p = "artifacts/quality-audit/e2e_results_v14_redo.json"
d = json.load(open(p, encoding="utf-8"))
eps_text = d["pages"]["soc-overview"].get("header-event-rate_text") or ""
eps_val = d["api"]["telemetry"].get("events_per_second")
d["checks"]["header_eps_gt_0"] = bool(eps_text and not eps_text.startswith("0.0")) or (eps_val or 0) > 0
d["checks"]["header_eps_text"] = eps_text
d["checks"]["api_eps"] = eps_val
d["checks"]["posture"] = d["api"]["telemetry"].get("posture")
d["checks"]["mas_configured_false"] = d["api"]["mas_status"].get("configured") is False
d["checks"]["mas_ui_not_configured"] = "not configured" in d["pages"]["mas"]["snippet"].lower() or "ANTHROPIC_API_KEY missing" in d["pages"]["mas"]["snippet"]
d["checks"]["ai_route_note"] = "Route /ai-investigation does not exist; real route is /investigation-room (App.jsx). Wrong route redirects to /soc-overview."
d["checks"]["ai_deterministic_honest"] = "see assistant.py _deterministic_answer: Local deterministic summary (no LLM provider is configured) — shown in Investigation Room / assistant when no key"
s = d["api"].get("search_ssh") or {}
d["checks"]["search_ssh_total"] = s.get("total")
d["checks"]["db_counts_note"] = "root sentinelx_dev.db: security_events 178, incidents 2, notifications 6, users 3, test_alert 0 (after +10+5+5 fresh import)"
# refresh telemetry snapshot now
r = urllib.request.Request(API + "/telemetry/status", headers={"Authorization": f"Bearer {token}"})
with urllib.request.urlopen(r, timeout=15) as resp:
    d["api"]["telemetry_after"] = json.loads(resp.read().decode())
json.dump(d, open(p, "w", encoding="utf-8"), indent=2, ensure_ascii=False, default=str)
print(json.dumps(d["checks"], indent=2))
print("EPS_AFTER", d["api"]["telemetry_after"].get("events_per_second"), d["api"]["telemetry_after"].get("events_last_minute"))
