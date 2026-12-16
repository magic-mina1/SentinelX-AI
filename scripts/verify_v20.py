"""v20: bell badge shows MAS notification from a live likely_compromise run;
clicking it opens /mas?run=<id> with the result; marking read decrements badge."""

import json
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:5173"
API = "http://127.0.0.1:8000/api/v1"
OUT = Path("artifacts/quality-audit/screenshots/v20")
OUT.mkdir(parents=True, exist_ok=True)
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"


def login() -> str:
    req = urllib.request.Request(
        API + "/auth/login",
        data=json.dumps({"email": "admin@sentinelx.local", "password": "SentinelX123!"}).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode())["access_token"]


def api_get(path: str, token: str):
    req = urllib.request.Request(API + path, headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode())


token = login()
unread_before = api_get("/notifications/unread-count", token)["unread_count"]
notes = api_get("/notifications?limit=50", token)["items"]
mas_unread = [
    n
    for n in notes
    if n.get("type") == "mas_likely_compromise" and not n.get("is_read")
]
results = {
    "unread_before": unread_before,
    "mas_unread_count": len(mas_unread),
    "mas_unread": [
        {
            "id": n["id"],
            "title": n["title"],
            "severity": n["severity"],
            "resource_id": n.get("resource_id"),
            "link": n.get("link"),
            "message": n["message"][:120],
        }
        for n in mas_unread
    ],
}

with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=CHROME, headless=True)
    ctx = browser.new_context(viewport={"width": 1366, "height": 900})
    page = ctx.new_page()
    console_errors = []
    page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
    page.goto(BASE + "/login", wait_until="networkidle")
    page.evaluate(
        """async ({t}) => {
          localStorage.setItem('sentinelx_jwt', t);
          localStorage.setItem('sentinelx-lang', 'en');
          localStorage.setItem('sentinelx-sidebar-collapsed', '0');
        }""",
        {"t": token},
    )
    page.goto(BASE + "/mas", wait_until="networkidle")
    page.wait_for_timeout(1800)
    results["mas_initial_has_result"] = page.locator("text=Analysis result").count() > 0
    badge = page.locator('[data-testid="notification-badge"]')
    results["badge_before"] = badge.inner_text().strip() if badge.count() else "0"
    page.screenshot(path=str(OUT / "mas-notification-bell.png"), full_page=False)

    page.click('[data-testid="notification-bell"]')
    page.wait_for_selector('[data-testid="notification-dropdown"]', timeout=10000)
    page.wait_for_timeout(1500)
    dropdown_text = page.locator('[data-testid="notification-dropdown"]').inner_text()
    results["dropdown_text"] = dropdown_text[:600]
    results["mas_items"] = page.locator(
        '[data-testid="notification-item"][data-notification-type="mas_likely_compromise"]'
    ).count()
    page.screenshot(path=str(OUT / "mas-notification-dropdown.png"), full_page=False)

    target = page.locator(
        '[data-testid="notification-item"][data-notification-type="mas_likely_compromise"]'
    ).first
    expected_run = results["mas_unread"][0]["resource_id"] if mas_unread else None
    target.click()
    page.wait_for_url("**/mas?run=*", timeout=15000)
    page.wait_for_selector("text=Analysis result", timeout=30000)
    page.wait_for_timeout(1200)
    results["navigated_url"] = page.url
    results["url_has_expected_run"] = bool(expected_run and expected_run in page.url)
    results["result_shown"] = page.locator("text=Analysis result").count() > 0
    page.screenshot(path=str(OUT / "mas-run-from-notification.png"), full_page=False)

    page.wait_for_timeout(800)
    badge2 = page.locator('[data-testid="notification-badge"]')
    results["badge_after_read"] = badge2.inner_text().strip() if badge2.count() else "0"
    unread_after = api_get("/notifications/unread-count", token)["unread_count"]
    results["unread_after"] = unread_after

    # Investigation room: check whether deterministic fallback text is visible.
    page.goto(
        BASE + "/investigation-room?investigation=4f51ccbe-a0d3-47eb-87ca-ddfadf2524c4",
        wait_until="networkidle",
    )
    page.wait_for_timeout(2500)
    inv_text = page.locator("body").inner_text()
    results["inv_has_deterministic_phrase"] = "Deterministic fallback" in inv_text
    results["inv_has_deterministic_any"] = "deterministic" in inv_text.lower()
    results["inv_text_sample"] = inv_text[:300]
    page.screenshot(path=str(OUT / "investigation-room-v20.png"), full_page=False)
    results["console_errors"] = console_errors
    browser.close()

results["checks"] = {
    "no_auto_selected_result": results["mas_initial_has_result"] is False,
    "badge_matches_unread": results["badge_before"] == str(results["unread_before"])
    or (results["unread_before"] > 99 and results["badge_before"] == "99+"),
    "mas_notification_in_dropdown": results["mas_items"] >= 1,
    "notification_title_present": "MAS verdict:" in results["dropdown_text"],
    "click_opens_mas_run": "/mas?run=" in results["navigated_url"],
    "url_has_expected_run": results["url_has_expected_run"],
    "result_shown_from_notification": results["result_shown"],
    "badge_decremented_after_read": results["unread_after"] == results["unread_before"] - 1,
}
Path("artifacts/quality-audit/e2e_results_v20.json").write_text(
    json.dumps(results, indent=2, ensure_ascii=False, default=str), encoding="utf-8"
)
print(json.dumps(results, indent=2, ensure_ascii=False, default=str))
