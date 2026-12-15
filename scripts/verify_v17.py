"""Phase B v17: Playwright checks for sidebar toggle once, EPS tooltip, automation details, enhanced search."""

import json
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:5173"
API = "http://127.0.0.1:8000/api/v1"
OUT = Path("artifacts/quality-audit/screenshots/v17")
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
results["api"]["search_ssh"] = api_get("/search?q=ssh&limit=10")
results["api"]["search_t1110"] = api_get("/search?q=T1110&limit=10")
results["api"]["search_ip"] = api_get("/search?q=203.0.113.50&limit=10")
results["api"]["search_empty"] = api_get("/search?q=%20&limit=10")

routes = [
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


def brand_count(page):
    return page.evaluate(
        """() => {
          const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
          let total = 0, inSidebar = 0, inHeader = 0;
          while (walker.nextNode()) {
            const t = walker.currentNode.textContent || '';
            if (t.includes('SentinelX-AI')) {
              total++;
              const root = walker.currentNode.parentElement;
              if (root.closest('#app-sidebar')) inSidebar++;
              if (root.closest('header')) inHeader++;
            }
          }
          return {total, inSidebar, inHeader};
        }"""
    )


with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=CHROME, headless=True)
    ctx = browser.new_context(viewport={"width": 1280, "height": 800})
    page = ctx.new_page()
    page.goto(BASE + "/login", wait_until="networkidle")
    page.evaluate(
        """async ({t}) => { localStorage.setItem('sentinelx_jwt', t); localStorage.setItem('sentinelx-lang', 'en'); }""",
        {"t": token},
    )

    # 1. Desktop 1280x800: toggle once inside sidebar, brand once, title
    page.goto(BASE + "/soc-overview", wait_until="networkidle")
    page.wait_for_timeout(3000)
    toggle_count = page.locator('[data-testid="sidebar-toggle"]').count()
    toggle_in_sidebar = page.locator('#app-sidebar [data-testid="sidebar-toggle"]').count()
    toggle_in_header = page.locator('header [data-testid="sidebar-toggle"]').count()
    toggle_visible = page.locator('[data-testid="sidebar-toggle"]').is_visible()
    brand = brand_count(page)
    title = page.locator('[data-testid="header-page-title"]').inner_text()
    results["checks"]["toggle_count"] = toggle_count
    results["checks"]["toggle_in_sidebar"] = toggle_in_sidebar
    results["checks"]["toggle_in_header"] = toggle_in_header
    results["checks"]["toggle_visible_desktop"] = toggle_visible
    results["checks"]["brand_count_desktop"] = brand
    results["checks"]["page_title"] = title
    page.screenshot(path=str(OUT / "sidebar-toggle-once.png"), full_page=False)

    # 2. EPS tooltip at 1920x1080 (rate pill is 2xl+)
    page.set_viewport_size({"width": 1920, "height": 1080})
    page.goto(BASE + "/soc-overview", wait_until="networkidle")
    page.wait_for_timeout(2500)
    rate = page.locator('[data-testid="header-event-rate"]')
    tooltip = page.locator('[data-testid="header-event-rate-tooltip"]')
    hidden_before = not tooltip.is_visible()
    rate.hover()
    page.wait_for_timeout(400)
    visible_after = tooltip.is_visible()
    tooltip_text = tooltip.inner_text()
    results["checks"]["eps_tooltip_hidden_before"] = hidden_before
    results["checks"]["eps_tooltip_visible_on_hover"] = visible_after
    results["checks"]["eps_tooltip_text"] = tooltip_text
    results["checks"]["eps_tooltip_mentions_60s"] = "last 60 seconds" in tooltip_text
    page.screenshot(path=str(OUT / "header-tooltip-events-sec.png"), full_page=False)

    # 3. Mobile 375x667
    page.set_viewport_size({"width": 375, "height": 667})
    page.goto(BASE + "/soc-overview", wait_until="networkidle")
    page.wait_for_timeout(2500)
    results["checks"]["mobile_emblem_visible"] = page.locator("header svg").first.is_visible()
    results["checks"]["mobile_header_has_brand_text"] = page.evaluate(
        "() => !!document.querySelector('header') && document.querySelector('header').innerText.includes('SentinelX-AI')"
    )
    results["checks"]["mobile_menu_toggle_visible"] = page.locator(
        '[data-testid="mobile-sidebar-toggle"]'
    ).is_visible()
    results["checks"]["mobile_sidebar_toggle_visible"] = page.locator(
        '[data-testid="sidebar-toggle"]'
    ).is_visible()
    results["checks"]["mobile_page_title"] = page.locator(
        '[data-testid="header-page-title"]'
    ).inner_text()

    # 4. Automation center
    page.set_viewport_size({"width": 1280, "height": 800})
    page.goto(BASE + "/automation-center", wait_until="networkidle")
    page.wait_for_timeout(3000)
    body = page.locator("body").inner_text()
    banner = page.locator('[data-testid="automation-banner"]')
    results["checks"]["automation_banner_state"] = (
        banner.get_attribute("data-state") if banner.count() else None
    )
    results["checks"]["automation_banner_has_reason"] = (
        "placeholder URL" in (banner.inner_text() if banner.count() else "")
    )
    results["checks"]["automation_http_404_badge"] = page.locator(
        '[data-testid="automation-run-http-status"]'
    ).count()
    results["checks"]["automation_error_message_visible"] = page.locator(
        '[data-testid="automation-run-error"]'
    ).count()
    page.screenshot(path=str(OUT / "automation-error-details.png"), full_page=False)

    # 5. Search UX
    page.goto(BASE + "/soc-overview", wait_until="networkidle")
    page.wait_for_timeout(2000)
    inp = page.locator('[data-testid="global-search-input"]')
    dropdown = page.locator('[data-testid="global-search-results"]')
    inp.click()
    inp.type("ssh", delay=30)
    page.wait_for_timeout(1800)
    results["checks"]["search_ssh_dropdown_visible"] = dropdown.is_visible()
    results["checks"]["search_ssh_item_count"] = page.locator(
        '[data-testid="global-search-item"]'
    ).count()
    results["checks"]["search_ssh_groups"] = page.evaluate(
        "() => Array.from(document.querySelectorAll('[data-testid^=\"global-search-group-\"]')).map(e => e.getAttribute('data-testid'))"
    )
    results["checks"]["search_ssh_highlight_marks"] = page.locator(
        "#global-search-results mark"
    ).count()
    page.screenshot(path=str(OUT / "search-dropdown-ssh.png"), full_page=False)
    # keyboard: ArrowDown then Enter
    inp.press("ArrowDown")
    inp.press("Enter")
    page.wait_for_timeout(1500)
    results["checks"]["search_keyboard_url"] = page.url

    # deep-link click from another page
    page.goto(BASE + "/settings", wait_until="networkidle")
    page.wait_for_timeout(2000)
    inp = page.locator('[data-testid="global-search-input"]')
    inp.click()
    inp.type("ssh", delay=30)
    page.wait_for_timeout(1800)
    results["checks"]["search_from_settings_open"] = page.locator(
        '[data-testid="global-search-results"]'
    ).is_visible()
    first_item = page.locator('[data-testid="global-search-item"]').first
    first_type = first_item.get_attribute("data-type")
    first_item.click()
    page.wait_for_timeout(1500)
    results["checks"]["search_click_type"] = first_type
    results["checks"]["search_click_url"] = page.url

    # technique search
    page.goto(BASE + "/soc-overview", wait_until="networkidle")
    page.wait_for_timeout(1500)
    inp = page.locator('[data-testid="global-search-input"]')
    inp.click()
    inp.type("T1110", delay=30)
    page.wait_for_timeout(1800)
    tech_items = page.locator('[data-testid="global-search-item"][data-type="technique"]')
    results["checks"]["search_t1110_technique_count"] = tech_items.count()
    if tech_items.count():
        tech_items.first.click()
        page.wait_for_timeout(2000)
        results["checks"]["search_t1110_url"] = page.url
        results["checks"]["timeline_technique_filter_visible"] = page.locator(
            '[data-testid="timeline-technique-filter"]'
        ).is_visible()
        results["checks"]["timeline_technique_matched"] = page.locator(
            '[data-testid="timeline-technique-chip"][data-matched="true"]'
        ).count()

    # IP search
    page.goto(BASE + "/soc-overview", wait_until="networkidle")
    page.wait_for_timeout(1500)
    inp = page.locator('[data-testid="global-search-input"]')
    inp.click()
    inp.type("203.0.113.50", delay=20)
    page.wait_for_timeout(1800)
    results["checks"]["search_ip_types"] = page.evaluate(
        "() => Array.from(new Set(Array.from(document.querySelectorAll('[data-testid=\"global-search-item\"]')).map(e => e.getAttribute('data-type'))))"
    )

    # empty state
    inp = page.locator('[data-testid="global-search-input"]')
    inp.fill("")
    inp.type("zzzzzz", delay=20)
    page.wait_for_timeout(1800)
    empty = page.locator('[data-testid="global-search-empty"]')
    results["checks"]["search_empty_visible"] = empty.is_visible()
    results["checks"]["search_empty_text"] = empty.inner_text() if empty.is_visible() else ""
    page.screenshot(path=str(OUT / "search-empty-state.png"), full_page=False)

    # 6. Regression on all routes
    for route in routes:
        page.goto(BASE + "/" + route, wait_until="networkidle")
        page.wait_for_timeout(1800)
        b = page.locator("body").inner_text()
        results["pages"][route] = {
            "title": page.locator('[data-testid="header-page-title"]').inner_text(),
            "has_404": "Request failed (404)" in b,
            "has_500": "Request failed (500)" in b,
        }
    browser.close()

c = results["checks"]
c["no_regression_404_500"] = all(
    not v["has_404"] and not v["has_500"] for v in results["pages"].values()
)
c["mas_configured_false"] = results["api"]["mas_status"].get("configured") is False
c["api_search_results_have_link"] = all(
    "link" in i for i in results["api"]["search_ssh"]["results"]
)

Path("artifacts/quality-audit/e2e_results_v17.json").write_text(
    json.dumps(results, indent=2, ensure_ascii=False, default=str), encoding="utf-8"
)
print(json.dumps({k: v for k, v in c.items() if k != "eps_tooltip_text"}, indent=2, ensure_ascii=False))
print("EPS TOOLTIP:", repr(results["checks"]["eps_tooltip_text"]))
print("WROTE artifacts/quality-audit/e2e_results_v17.json")
