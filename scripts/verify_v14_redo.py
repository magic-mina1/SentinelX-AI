"""Phase A v14 redo: Playwright checks on root DB + screenshots v14-redo."""
import json
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:5173"
API = "http://127.0.0.1:8000/api/v1"
OUT = Path("artifacts/quality-audit/screenshots/v14-redo")
OUT.mkdir(parents=True, exist_ok=True)
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"

login_req = urllib.request.Request(
    API + "/auth/login",
    data=json.dumps({"email": "admin@sentinelx.local", "password": "SentinelX123!"}).encode(),
    headers={"Content-Type": "application/json"},
    method="POST",
)
with urllib.request.urlopen(login_req, timeout=15) as resp:
    token = json.loads(resp.read().decode())["access_token"]

PAGES = [
    ("soc-overview", "/soc-overview", "header eps"),
    ("live-events", "/live-events", "live"),
    ("incident-center", "/incident-center", "inc"),
    ("reports", "/reports", "rep"),
    ("notifications", "/notifications", "notif"),
    ("settings", "/settings", "set"),
    ("mas", "/mas", "mas"),
    ("ai-investigation", "/ai-investigation", "ai"),
]

results = {"api": {}, "pages": {}}

def api_get(path):
    r = urllib.request.Request(API + path, headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(r, timeout=15) as resp:
        return json.loads(resp.read().decode())

results["api"]["me"] = api_get("/auth/me")
results["api"]["telemetry"] = api_get("/telemetry/status")
results["api"]["mas_status"] = api_get("/mas/status")
results["api"]["search_ssh"] = None
try:
    results["api"]["search_ssh"] = api_get("/search?q=ssh")
except Exception as exc:  # noqa: BLE001
    results["api"]["search_ssh_error"] = str(exc)

with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=CHROME, headless=True)
    page = browser.new_page(viewport={"width": 1920, "height": 1080})
    page.goto(BASE + "/login", wait_until="networkidle")
    page.evaluate(
        """async ({t}) => { localStorage.setItem('sentinelx_jwt', t); localStorage.setItem('sentinelx-lang', 'en'); }""",
        {"t": token},
    )
    for slug, route, _tag in PAGES:
        page.goto(BASE + route, wait_until="networkidle")
        page.wait_for_timeout(3000)
        body = page.locator("body").inner_text()
        info = {
            "route": route,
            "has_404_text": "Request failed (404)" in body,
            "has_500_text": "Request failed (500)" in body,
            "snippet": body[:1200],
        }
        if slug == "soc-overview":
            for tid in ("header-posture", "header-event-rate"):
                loc = page.get_by_test_id(tid)
                info[f"{tid}_text"] = loc.first.inner_text().strip() if loc.count() else None
            info["data_posture"] = (
                page.get_by_test_id("header-posture").first.get_attribute("data-posture")
                if page.get_by_test_id("header-posture").count()
                else None
            )
            page.screenshot(path=str(OUT / "header-live-eps.png"), full_page=True)
        if slug == "live-events":
            info["has_rule_5710"] = "5710" in body
            info["has_203_0_113_50"] = "203.0.113.50" in body
            page.screenshot(path=str(OUT / "live-events-imported.png"), full_page=True)
        if slug == "incident-center":
            info["has_203_0_113_50"] = "203.0.113.50" in body
            info["has_8_220"] = "8.220.202.246" in body
        if slug == "reports":
            info["has_168"] = "168" in body
        if slug == "notifications":
            info["has_send_test_alert"] = "Send test alert" in body or "Send Test Alert" in body
            info["has_request_failed"] = "Request failed" in body
            info["has_open_incident"] = "Open incident" in body
            page.screenshot(path=str(OUT / "notifications-real.png"), full_page=True)
        if slug == "mas":
            info["configured_false"] = "configured" in body.lower() and "false" in body.lower()
        if slug == "ai-investigation":
            info["has_deterministic"] = "Deterministic fallback" in body
        results["pages"][slug] = info
        print(slug, "404:", info["has_404_text"], "500:", info["has_500_text"])
    browser.close()

results["checks"] = {
    "header_posture_elevated": results["pages"]["soc-overview"].get("data_posture") == "elevated",
    "header_eps_gt_0": None,
}
text = results["pages"]["soc-overview"].get("header-event-rate_text") or ""
results["checks"]["header_eps_text"] = text
results["checks"]["mas_configured_false"] = results["api"]["mas_status"].get("configured") is False
results["checks"]["notifications_no_send_button"] = not results["pages"]["notifications"]["has_send_test_alert"]
results["checks"]["notifications_no_request_failed"] = not results["pages"]["notifications"]["has_request_failed"]
results["checks"]["ai_deterministic_honest"] = bool(results["pages"]["ai-investigation"]["has_deterministic"])

Path("artifacts/quality-audit/e2e_results_v14_redo.json").write_text(
    json.dumps(results, indent=2, ensure_ascii=False, default=str), encoding="utf-8"
)
print(json.dumps(results["checks"], indent=2))
print("TELEMETRY_EPS", results["api"]["telemetry"].get("events_per_second"), "POSTURE", results["api"]["telemetry"].get("posture"))
print("WROTE artifacts/quality-audit/e2e_results_v14_redo.json")
