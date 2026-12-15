"""v13: header chips visible at a real 1920px viewport, no CSS override injected.

Also checks the Send Test Alert notice stays visible after load().
"""
import json
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:5173"
API = "http://127.0.0.1:8000/api/v1"
OUT = Path("artifacts/quality-audit/screenshots/v13")
OUT.mkdir(parents=True, exist_ok=True)
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"

login_req = urllib.request.Request(
    API + "/auth/login",
    data=json.dumps({"email": "admin@sentinelx.local", "password": "SentinelX123!"}).encode(),
    headers={"Content-Type": "application/json"},
    method="POST",
)
with urllib.request.urlopen(login_req, timeout=10) as resp:
    token = json.loads(resp.read().decode())["access_token"]

checks: dict = {}
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=CHROME, headless=True)
    page = browser.new_page(viewport={"width": 1920, "height": 1080})
    page.goto(BASE + "/login", wait_until="networkidle")
    page.evaluate(
        """async ({t}) => { localStorage.setItem('sentinelx_jwt', t); localStorage.setItem('sentinelx-lang', 'en'); }""",
        {"t": token},
    )
    page.goto(BASE + "/notifications", wait_until="networkidle")
    page.wait_for_timeout(2500)
    # NO style injection here: chips must be visible by the real 2xl breakpoint.
    for testid in ("header-posture", "header-event-rate"):
        loc = page.get_by_test_id(testid)
        checks[f"{testid}_count"] = loc.count()
        checks[f"{testid}_visible"] = bool(loc.count() and loc.first.is_visible())
        checks[f"{testid}_text"] = loc.first.inner_text().strip() if loc.count() else None
    checks["header_posture_data"] = (
        page.get_by_test_id("header-posture").first.get_attribute("data-posture")
        if page.get_by_test_id("header-posture").count()
        else None
    )
    page.screenshot(path=str(OUT / "header-real-viewport.png"), full_page=True)

    btn = page.get_by_test_id("send-test-alert")
    if btn.count() and btn.first.is_visible():
        btn.first.click()
        page.wait_for_timeout(3500)
        body = page.locator("body").inner_text()
        checks["notice_after_send_visible"] = "Test alert sent" in body
        checks["no_404_text"] = "Request failed (404)" not in body
        page.screenshot(path=str(OUT / "notifications-notice-fixed.png"), full_page=True)
    browser.close()

print(json.dumps(checks, indent=2))
Path("artifacts/quality-audit/e2e_results_v13.json").write_text(
    json.dumps({"checks": checks}, indent=2), encoding="utf-8"
)
