"""Live browser verification for v12 on http://127.0.0.1:5173 (system Chrome)."""

import json
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:5173"
API = "http://127.0.0.1:8000/api/v1"
OUT = Path("artifacts/quality-audit/screenshots/v12")
RESULTS = Path("artifacts/quality-audit/e2e_results_v12.json")
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"

results: dict = {"checks": {}}


def api_get(path: str, token: str | None = None):
    req = urllib.request.Request(API + path)
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode() or "{}")


# Real login through the API (proves the same DB user works).
login_req = urllib.request.Request(
    API + "/auth/login",
    data=json.dumps({"email": "admin@sentinelx.local", "password": "SentinelX123!"}).encode(),
    headers={"Content-Type": "application/json"},
    method="POST",
)
with urllib.request.urlopen(login_req, timeout=10) as resp:
    login_body = json.loads(resp.read().decode())
token = login_body["access_token"]

status, me = api_get("/auth/me", token)
results["checks"]["auth_me_status"] = status
results["checks"]["auth_me_full_name"] = me.get("full_name")
results["checks"]["auth_me_role"] = me.get("role")

status, notifs = api_get("/notifications?limit=100", token)
results["checks"]["notifications_status_before"] = status
results["checks"]["notifications_total_before"] = notifs.get("total")

status, tele = api_get("/telemetry/status", token)
results["checks"]["telemetry_status"] = status
results["checks"]["telemetry_posture"] = tele.get("posture")
results["checks"]["telemetry_events_per_second"] = tele.get("events_per_second")

with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=CHROME, headless=True)
    page = browser.new_page(viewport={"width": 1920, "height": 1080})
    page.goto(BASE + "/login", wait_until="networkidle")
    page.evaluate(
        """async ({token}) => {
          localStorage.setItem('sentinelx_jwt', token);
          localStorage.setItem('sentinelx-lang', 'en');
        }""",
        {"token": token},
    )
    # Force the two-exact-breakpoint header chips to be visible (hidden below 2xl).
    page.goto(BASE + "/notifications", wait_until="networkidle")
    page.evaluate(
        """() => {
          document.querySelectorAll('[data-testid]').forEach(() => {});
          const style = document.createElement('style');
          style.id = 'v12-wide';
          style.textContent = '@media (max-width: 1535px) { .hidden\\\\:2xl\\\\:flex { display: flex !important; } }';
          document.head.appendChild(style);
        }"""
    )
    page.wait_for_timeout(2500)

    body_text = page.locator("body").inner_text()
    results["checks"]["notifications_page_has_404_text"] = "Request failed (404)" in body_text
    results["checks"]["notifications_page_has_empty_state"] = "No notifications yet" in body_text
    results["checks"]["sidebar_count"] = page.locator("#app-sidebar").count()
    results["checks"]["sidebar_has_admin_name"] = "Abdullah Hammad" in body_text

    def chip_text(testid: str) -> str | None:
        loc = page.get_by_test_id(testid)
        if loc.count() == 0:
            return None
        return loc.first.inner_text().strip()

    posture_el = page.get_by_test_id("header-posture")
    results["checks"]["header_posture_data_value"] = (
        posture_el.first.get_attribute("data-posture") if posture_el.count() else None
    )
    results["checks"]["header_posture_before_alert"] = chip_text("header-posture")
    results["checks"]["header_event_rate_before_alert"] = chip_text("header-event-rate")
    page.screenshot(path=str(OUT / "notifications-fixed.png"), full_page=True)

    btn = page.get_by_test_id("send-test-alert")
    results["checks"]["send_test_alert_button_visible"] = btn.count() > 0 and btn.first.is_visible()
    if results["checks"]["send_test_alert_button_visible"]:
        btn.first.click()
        page.wait_for_timeout(3000)
        body_text2 = page.locator("body").inner_text()
        results["checks"]["test_alert_row_visible"] = "Test Alert" in body_text2
        page.screenshot(path=str(OUT / "notifications-with-alert.png"), full_page=True)

    page.wait_for_timeout(1500)
    results["checks"]["header_posture_after_alert"] = chip_text("header-posture")
    results["checks"]["header_event_rate_after_alert"] = chip_text("header-event-rate")
    page.screenshot(path=str(OUT / "header-fixed.png"), full_page=True)
    browser.close()

status, after = api_get("/notifications?limit=100", token)
results["checks"]["notifications_status_after"] = status
results["checks"]["notifications_total_after"] = after.get("total")
results["checks"]["notifications_unread_after"] = after.get("unread_count")

RESULTS.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
print(json.dumps(results, indent=2, ensure_ascii=False))
