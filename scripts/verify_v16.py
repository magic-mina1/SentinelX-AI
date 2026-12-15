"""Phase B v16: Playwright checks for logo-once, header title, EPS tooltip, automation error details."""

import json
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:5173"
API = "http://127.0.0.1:8000/api/v1"
OUT = Path("artifacts/quality-audit/screenshots/v16")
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


def api_get(path):
    r = urllib.request.Request(API + path, headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(r, timeout=15) as resp:
        return json.loads(resp.read().decode())


results = {"api": {}, "checks": {}, "pages": {}}
results["api"]["automation_status"] = api_get("/automation/status")
results["api"]["automation_runs"] = api_get("/automation/runs?limit=5")
results["api"]["telemetry"] = api_get("/telemetry/status")
results["api"]["mas_status"] = api_get("/mas/status")

routes = [
    "soc-overview",
    "live-events",
    "incident-center",
    "investigation-room",
    "mas",
    "attack-timeline",
    "response-center",
    "automation-center",
    "agents-infrastructure",
    "reports",
    "notifications",
    "settings",
]

with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=CHROME, headless=True)
    ctx = browser.new_context(viewport={"width": 1280, "height": 800})
    page = ctx.new_page()
    page.goto(BASE + "/login", wait_until="networkidle")
    page.evaluate(
        """async ({t}) => { localStorage.setItem('sentinelx_jwt', t); localStorage.setItem('sentinelx-lang', 'en'); }""",
        {"t": token},
    )

    # 1. Logo once + page title at 1280x800
    page.goto(BASE + "/soc-overview", wait_until="networkidle")
    page.wait_for_timeout(3000)
    count = page.evaluate(
        """() => {
          const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
          let n = 0, inSidebar = 0, inHeader = 0;
          while (walker.nextNode()) {
            const t = walker.currentNode.textContent || '';
            if (t.includes('SentinelX-AI')) {
              n++;
              if (walker.currentNode.parentElement.closest('#app-sidebar')) inSidebar++;
              if (walker.currentNode.parentElement.closest('header')) inHeader++;
            }
          }
          return {total: n, inSidebar, inHeader};
        }"""
    )
    title_text = page.locator('[data-testid="header-page-title"]').inner_text()
    results["checks"]["desktop_brand_count"] = count
    results["checks"]["desktop_page_title"] = title_text
    results["checks"]["desktop_single_brand_in_sidebar"] = (
        count["total"] == 1 and count["inSidebar"] == 1 and count["inHeader"] == 0
    )
    results["checks"]["desktop_title_soc_overview"] = title_text.strip() == "SOC Overview"
    page.screenshot(path=str(OUT / "logo-once-page-title.png"), full_page=False)

    # 2. EPS tooltip at wide viewport (rate pill is 2xl+)
    page.set_viewport_size({"width": 1920, "height": 1080})
    page.goto(BASE + "/soc-overview", wait_until="networkidle")
    page.wait_for_timeout(2500)
    rate = page.locator('[data-testid="header-event-rate"]')
    tooltip = page.locator('[data-testid="header-event-rate-tooltip"]')
    visible_before = tooltip.is_visible()
    rate.hover()
    page.wait_for_timeout(400)
    visible_after = tooltip.is_visible()
    tooltip_text = tooltip.inner_text()
    results["checks"]["eps_tooltip_hidden_before_hover"] = not visible_before
    results["checks"]["eps_tooltip_visible_on_hover"] = visible_after
    results["checks"]["eps_tooltip_text"] = tooltip_text
    results["checks"]["eps_tooltip_mentions_60s"] = "last 60 seconds" in tooltip_text
    page.screenshot(path=str(OUT / "eps-tooltip.png"), full_page=False)

    # 3. Automation center error details + banner
    page.goto(BASE + "/automation-center", wait_until="networkidle")
    page.wait_for_timeout(3000)
    body = page.locator("body").inner_text()
    banner = page.locator('[data-testid="automation-banner"]')
    results["checks"]["automation_banner_state"] = (
        banner.get_attribute("data-state") if banner.count() else None
    )
    results["checks"]["automation_banner_text"] = (
        banner.inner_text() if banner.count() else ""
    )
    results["checks"]["automation_has_http_404"] = "HTTP 404" in body
    results["checks"]["automation_has_error_message"] = page.locator(
        '[data-testid="automation-run-error"]'
    ).count() > 0
    results["checks"]["automation_no_404_500"] = (
        "Request failed (404)" not in body and "Request failed (500)" not in body
    )
    page.screenshot(path=str(OUT / "automation-error-details.png"), full_page=False)

    # 4. Mobile 375x667
    page.set_viewport_size({"width": 375, "height": 667})
    page.goto(BASE + "/soc-overview", wait_until="networkidle")
    page.wait_for_timeout(2500)
    emblem_visible = page.locator("header svg").first.is_visible()
    title_mobile = page.locator('[data-testid="header-page-title"]').inner_text()
    header_brand_text = page.evaluate(
        """() => {
          const header = document.querySelector('header');
          return header ? header.innerText.includes('SentinelX-AI') : null;
        }"""
    )
    results["checks"]["mobile_emblem_visible"] = emblem_visible
    results["checks"]["mobile_title"] = title_mobile
    results["checks"]["mobile_header_no_brand_text"] = header_brand_text is False
    page.screenshot(path=str(OUT / "mobile-header-emblem.png"), full_page=False)

    # 5. Regression across all routes at 1280x800
    page.set_viewport_size({"width": 1280, "height": 800})
    for route in routes:
        page.goto(BASE + "/" + route, wait_until="networkidle")
        page.wait_for_timeout(2000)
        body = page.locator("body").inner_text()
        title = page.locator('[data-testid="header-page-title"]').inner_text()
        results["pages"][route] = {
            "title": title,
            "has_404": "Request failed (404)" in body,
            "has_500": "Request failed (500)" in body,
        }
        print(route, "title:", title)
    browser.close()

c = results["checks"]
c["no_regression_404_500"] = all(
    not v["has_404"] and not v["has_500"] for v in results["pages"].values()
)
c["mas_configured_false"] = results["api"]["mas_status"].get("configured") is False
c["api_runs_have_derived_fields"] = all(
    "error_message" in i and "response_status" in i
    for i in results["api"]["automation_runs"]["items"]
)
c["api_status_has_state"] = "state" in results["api"]["automation_status"]

Path("artifacts/quality-audit/e2e_results_v16.json").write_text(
    json.dumps(results, indent=2, ensure_ascii=False, default=str), encoding="utf-8"
)
print(json.dumps({k: v for k, v in c.items() if k != "eps_tooltip_text"}, indent=2, ensure_ascii=False))
print("EPS TOOLTIP:", repr(results["checks"]["eps_tooltip_text"]))
print("WROTE artifacts/quality-audit/e2e_results_v16.json")
