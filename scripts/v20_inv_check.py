"""v20: locate deterministic fallback text and 404 URL on /investigation-room."""

import json
import re
import urllib.request

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:5173"
API = "http://127.0.0.1:8000/api/v1"

req = urllib.request.Request(
    API + "/auth/login",
    data=json.dumps({"email": "admin@sentinelx.local", "password": "SentinelX123!"}).encode(),
    headers={"Content-Type": "application/json"},
    method="POST",
)
with urllib.request.urlopen(req, timeout=15) as resp:
    token = json.loads(resp.read().decode())["access_token"]

with sync_playwright() as pw:
    browser = pw.chromium.launch(
        executable_path=r"C:\Program Files\Google\Chrome\Application\chrome.exe", headless=True
    )
    page = browser.new_page(viewport={"width": 1366, "height": 900})
    failed = []
    page.on("response", lambda r: failed.append(f"{r.status} {r.url}") if r.status >= 400 else None)
    page.goto(BASE + "/login", wait_until="networkidle")
    page.evaluate(
        "(t) => { localStorage.setItem('sentinelx_jwt', t); localStorage.setItem('sentinelx-lang', 'en'); }",
        token,
    )
    page.goto(
        BASE + "/investigation-room?investigation=4f51ccbe-a0d3-47eb-87ca-ddfadf2524c4",
        wait_until="networkidle",
    )
    page.wait_for_timeout(2500)
    text = page.locator("body").inner_text()
    idx = text.find("Deterministic fallback")
    print("failed:", failed)
    print("context:", repr(text[max(0, idx - 200) : idx + 250]) if idx >= 0 else "not found")
    for m in re.finditer("(?i)deterministic", text):
        s = max(0, m.start() - 80)
        print("match:", repr(text[s : m.end() + 120]))
    browser.close()
