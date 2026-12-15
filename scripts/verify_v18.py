"""Phase B v18: sidebar swap toggle (sidebar when expanded, header when collapsed)."""

import json
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:5173"
API = "http://127.0.0.1:8000/api/v1"
OUT = Path("artifacts/quality-audit/screenshots/v18")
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

results = {"checks": {}}


def brand_count(page):
    return page.evaluate(
        """() => {
          const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
          let total = 0, inSidebar = 0;
          while (walker.nextNode()) {
            const t = walker.currentNode.textContent || '';
            if (t.includes('SentinelX-AI')) {
              total++;
              if (walker.currentNode.parentElement.closest('#app-sidebar')) inSidebar++;
            }
          }
          return {total, inSidebar};
        }"""
    )


with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=CHROME, headless=True)
    ctx = browser.new_context(viewport={"width": 1280, "height": 800})
    page = ctx.new_page()
    page.goto(BASE + "/login", wait_until="networkidle")
    page.evaluate(
        """async ({t}) => {
          localStorage.setItem('sentinelx_jwt', t);
          localStorage.setItem('sentinelx-lang', 'en');
          localStorage.setItem('sentinelx-sidebar-collapsed', '0');
        }""",
        {"t": token},
    )
    page.goto(BASE + "/soc-overview", wait_until="networkidle")
    page.wait_for_timeout(2500)

    def snap(label):
        return page.evaluate(
            """() => {
              const all = document.querySelectorAll('[data-testid="sidebar-toggle"]');
              const sidebar = document.getElementById('app-sidebar');
              const header = document.querySelector('header');
              const main = document.getElementById('main-content');
              const sb = sidebar ? sidebar.getBoundingClientRect() : null;
              const hb = header ? header.getBoundingClientRect() : null;
              const title = document.querySelector('[data-testid="header-page-title"]');
              const tb = title ? title.getBoundingClientRect() : null;
              const only = all[0] || null;
              const ob = only ? only.getBoundingClientRect() : null;
              return {
                toggleCount: all.length,
                inSidebar: document.querySelectorAll('#app-sidebar [data-testid="sidebar-toggle"]').length,
                inHeader: document.querySelectorAll('header [data-testid="sidebar-toggle"]').length,
                sidebarClass: sidebar ? sidebar.className : null,
                sidebarRight: sb ? Math.round(sb.right) : null,
                sidebarVisible: sb ? sb.right > 0 : false,
                toggleLeft: ob ? Math.round(ob.left) : null,
                titleLeft: tb ? Math.round(tb.left) : null,
                toggleBeforeTitle: ob && tb ? ob.left < tb.left : null,
                mainWidth: main ? Math.round(main.getBoundingClientRect().width) : null,
                toggleLabel: only ? (only.getAttribute('aria-label') || only.getAttribute('title')) : null,
                toggleIcon: only ? only.querySelector('svg') ? only.querySelector('svg').getAttribute('class') : null : null,
                stored: localStorage.getItem('sentinelx-sidebar-collapsed'),
              };
            }"""
        )

    # a) expanded default
    a = snap("a")
    a["brand"] = brand_count(page)
    results["a_expanded"] = a
    page.screenshot(path=str(OUT / "sidebar-expanded-toggle-inside.png"), full_page=False)

    # b) click sidebar toggle -> collapse
    page.locator('#app-sidebar [data-testid="sidebar-toggle"]').click()
    page.wait_for_timeout(500)
    b = snap("b")
    b["brand"] = brand_count(page)
    results["b_collapsed"] = b
    page.screenshot(path=str(OUT / "sidebar-collapsed-toggle-in-header.png"), full_page=False)

    # e) title attribute on collapsed toggle
    results["e_collapsed_title"] = page.locator('[data-testid="sidebar-toggle"]').get_attribute("title")

    # c) click header toggle -> expand
    page.locator('header [data-testid="sidebar-toggle"]').click()
    page.wait_for_timeout(500)
    c = snap("c")
    results["c_reopened"] = c
    results["e_expanded_title"] = page.locator('[data-testid="sidebar-toggle"]').get_attribute("title")
    page.screenshot(path=str(OUT / "sidebar-reopened.png"), full_page=False)

    # d) persistence: collapse, reload, still collapsed
    page.locator('#app-sidebar [data-testid="sidebar-toggle"]').click()
    page.wait_for_timeout(400)
    page.reload(wait_until="networkidle")
    page.wait_for_timeout(2000)
    d = snap("d")
    results["d_reload_collapsed"] = d
    page.locator('header [data-testid="sidebar-toggle"]').click()
    page.wait_for_timeout(400)
    page.reload(wait_until="networkidle")
    page.wait_for_timeout(2000)
    d2 = snap("d2")
    results["d_reload_expanded"] = d2

    # f-h) mobile drawer flow
    page.set_viewport_size({"width": 375, "height": 667})
    page.goto(BASE + "/soc-overview", wait_until="networkidle")
    page.wait_for_timeout(2000)
    f = snap("f")
    results["f_mobile_closed"] = f
    page.locator('header [data-testid="sidebar-toggle"]').click()
    page.wait_for_timeout(600)
    g = snap("g")
    results["g_mobile_open"] = g
    page.screenshot(path=str(OUT / "mobile-drawer-open.png"), full_page=False)
    page.locator('#app-sidebar [data-testid="sidebar-toggle"]').click()
    page.wait_for_timeout(600)
    h = snap("h")
    results["h_mobile_closed_again"] = h
    # backdrop close path
    page.locator('header [data-testid="sidebar-toggle"]').click()
    page.wait_for_timeout(500)
    page.mouse.click(360, 400)
    page.wait_for_timeout(600)
    results["h_mobile_backdrop_closed"] = snap("backdrop")
    browser.close()

c = results["checks"]
results["checks"] = {
    "a_expanded_toggle_one_in_sidebar": results["a_expanded"]["toggleCount"] == 1
    and results["a_expanded"]["inSidebar"] == 1
    and results["a_expanded"]["inHeader"] == 0,
    "a_brand_once": results["a_expanded"]["brand"] == {"total": 1, "inSidebar": 1},
    "b_collapsed_toggle_one_in_header": results["b_collapsed"]["toggleCount"] == 1
    and results["b_collapsed"]["inHeader"] == 1
    and results["b_collapsed"]["inSidebar"] == 0,
    "b_sidebar_hidden": results["b_collapsed"]["sidebarVisible"] is False,
    "b_toggle_before_title": results["b_collapsed"]["toggleBeforeTitle"] is True,
    "b_main_width_increased": (results["b_collapsed"]["mainWidth"] or 0)
    > (results["a_expanded"]["mainWidth"] or 0),
    "c_reopened_toggle_in_sidebar": results["c_reopened"]["toggleCount"] == 1
    and results["c_reopened"]["inSidebar"] == 1
    and results["c_reopened"]["inHeader"] == 0,
    "c_main_width_decreased": (results["c_reopened"]["mainWidth"] or 0)
    < (results["b_collapsed"]["mainWidth"] or 0),
    "d_reload_keeps_collapsed": results["d_reload_collapsed"]["toggleCount"] == 1
    and results["d_reload_collapsed"]["inHeader"] == 1
    and results["d_reload_collapsed"]["stored"] == "1",
    "d_reload_keeps_expanded": results["d_reload_expanded"]["toggleCount"] == 1
    and results["d_reload_expanded"]["inSidebar"] == 1
    and results["d_reload_expanded"]["stored"] == "0",
    "e_titles_match_state": results["e_collapsed_title"] == "Expand sidebar"
    and results["e_expanded_title"] == "Collapse sidebar",
    "f_mobile_closed_toggle_in_header": results["f_mobile_closed"]["toggleCount"] == 1
    and results["f_mobile_closed"]["inHeader"] == 1
    and results["f_mobile_closed"]["sidebarVisible"] is False,
    "g_mobile_open_toggle_in_drawer": results["g_mobile_open"]["toggleCount"] == 1
    and results["g_mobile_open"]["inSidebar"] == 1
    and results["g_mobile_open"]["inHeader"] == 0
    and results["g_mobile_open"]["sidebarVisible"] is True,
    "h_mobile_drawer_toggle_closes": results["h_mobile_closed_again"]["toggleCount"] == 1
    and results["h_mobile_closed_again"]["inHeader"] == 1,
    "h_mobile_backdrop_closes": results["h_mobile_backdrop_closed"]["toggleCount"] == 1
    and results["h_mobile_backdrop_closed"]["inHeader"] == 1,
}

Path("artifacts/quality-audit/e2e_results_v18.json").write_text(
    json.dumps(results, indent=2, ensure_ascii=False, default=str), encoding="utf-8"
)
print(json.dumps(results["checks"], indent=2))
print("MAIN WIDTH expanded/collapsed/reopened:",
      results["a_expanded"]["mainWidth"], results["b_collapsed"]["mainWidth"],
      results["c_reopened"]["mainWidth"])
print("WROTE artifacts/quality-audit/e2e_results_v18.json")
