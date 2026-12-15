"""Phase B v15: Playwright checks for the 4 fixed pages + Settings + regressions."""

import json
import re
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:5173"
API = "http://127.0.0.1:8000/api/v1"
OUT = Path("artifacts/quality-audit/screenshots/v15")
OUT.mkdir(parents=True, exist_ok=True)
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
ARABIC_RE = re.compile(r"[\u0600-\u06FF]")

login_req = urllib.request.Request(
    API + "/auth/login",
    data=json.dumps({"email": "admin@sentinelx.local", "password": "SentinelX123!"}).encode(),
    headers={"Content-Type": "application/json"},
    method="POST",
)
with urllib.request.urlopen(login_req, timeout=15) as resp:
    token = json.loads(resp.read().decode())["access_token"]


def api_get(path):
    r = urllib.request.Request(API + path, headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(r, timeout=15) as resp:
        return json.loads(resp.read().decode())


results = {"api": {}, "pages": {}, "checks": {}}
results["api"]["agents_status"] = api_get("/agents/status")
results["api"]["automation_status"] = api_get("/automation/status")
results["api"]["response_actions_pending"] = api_get("/response-actions?status=pending&limit=5")
results["api"]["mas_status"] = api_get("/mas/status")

pages = [
    ("attack-timeline", "/attack-timeline", ["185.199.110.72", "Repeated SSH failures", "Backdoor account created"]),
    ("response-center", "/response-center", ["ACT-01", "ACT-02", "INC-1047", "INC-1046"]),
    ("automation-center", "/automation-center", ["1420", "2 min ago", "15 min ago"]),
    ("agents-infrastructure", "/agents-infrastructure", ["CPU: 12%", "RAM: 256MB", "Heartbeat: Just now"]),
    ("settings", "/settings", ["Send test alert"]),
    ("soc-overview", "/soc-overview", []),
    ("notifications", "/notifications", ["Send test alert", "Send Test Alert"]),
    ("reports", "/reports", []),
    ("mas", "/mas", []),
    ("live-events", "/live-events", []),
    ("incident-center", "/incident-center", []),
    ("investigation-room", "/investigation-room", []),
]

with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=CHROME, headless=True)
    ctx = browser.new_context(viewport={"width": 1920, "height": 1080})
    page = ctx.new_page()
    page.goto(BASE + "/login", wait_until="networkidle")
    page.evaluate(
        """async ({t}) => { localStorage.setItem('sentinelx_jwt', t); localStorage.setItem('sentinelx-lang', 'en'); }""",
        {"t": token},
    )
    for slug, route, banned in pages:
        page.goto(BASE + route, wait_until="networkidle")
        page.wait_for_timeout(3500)
        body = page.locator("body").inner_text()
        info = {
            "route": route,
            "banned_found": [b for b in banned if b in body],
            "has_404": "Request failed (404)" in body,
            "has_500": "Request failed (500)" in body,
            "has_arabic": bool(ARABIC_RE.search(body)),
            "snippet": body[:900],
        }
        if slug == "settings":
            # open Notifications tab, look for the removed button + Severity dropdown
            page.get_by_text("Notifications", exact=False).first.click()
            page.wait_for_timeout(2000)
            notif_body = page.locator("body").inner_text()
            info["notifications_tab_has_send_test_alert"] = "Send test alert" in notif_body
            info["notifications_tab_has_severity_label"] = "Severity" in notif_body
            info["notifications_tab_has_arabic"] = bool(ARABIC_RE.search(notif_body))
            page.screenshot(path=str(OUT / "settings-notifications-en.png"), full_page=True)
        if slug == "attack-timeline":
            info["has_timeline_event_title"] = "SSH authentication failed" in body
            page.screenshot(path=str(OUT / "attack-timeline-real.png"), full_page=True)
        if slug == "response-center":
            info["has_no_pending_text"] = "No pending response actions" in body or "no response actions" in body.lower()
            page.screenshot(path=str(OUT / "response-center-real.png"), full_page=True)
        if slug == "automation-center":
            info["has_not_connected"] = "not connected" in body.lower() or "not configured" in body.lower()
            page.screenshot(path=str(OUT / "automation-center-real.png"), full_page=True)
        if slug == "agents-infrastructure":
            info["has_log_analyst"] = "log_analyst" in body
            info["has_never_run"] = "never" in body.lower() or "no agent runs" in body.lower()
            page.screenshot(path=str(OUT / "agents-infrastructure-real.png"), full_page=True)
        results["pages"][slug] = info
        print(slug, "banned:", info["banned_found"], "404:", info["has_404"], "arabic:", info["has_arabic"])
    browser.close()

c = results["checks"]
c["attack_timeline_no_banned"] = results["pages"]["attack-timeline"]["banned_found"] == []
c["response_center_no_banned"] = results["pages"]["response-center"]["banned_found"] == []
c["automation_center_no_banned"] = results["pages"]["automation-center"]["banned_found"] == []
c["agents_no_banned"] = results["pages"]["agents-infrastructure"]["banned_found"] == []
c["settings_no_send_test_alert"] = not results["pages"]["settings"].get("notifications_tab_has_send_test_alert", True)
c["settings_no_severity_dropdown"] = not results["pages"]["settings"].get("notifications_tab_has_severity_label", True)
c["settings_en_no_arabic"] = not results["pages"]["settings"].get("notifications_tab_has_arabic", True)
c["agents_status_rows"] = len(results["api"]["agents_status"])
c["automation_status_configured"] = results["api"]["automation_status"].get("configured")
c["mas_configured_false"] = results["api"]["mas_status"].get("configured") is False
c["no_regression_404_500"] = all(
    not v["has_404"] and not v["has_500"] for v in results["pages"].values()
)

Path("artifacts/quality-audit/e2e_results_v15.json").write_text(
    json.dumps(results, indent=2, ensure_ascii=False, default=str), encoding="utf-8"
)
print(json.dumps(c, indent=2, ensure_ascii=False))
print("WROTE artifacts/quality-audit/e2e_results_v15.json")
