"""Long-running check that the backend task stays healthy until session end."""

import json
import os
import time
import urllib.request
import urllib.error

API = "http://127.0.0.1:8000/api/v1"
MAX_WAITS = 60


def health_ok(label: str) -> bool:
    try:
        with urllib.request.urlopen(API + "/health", timeout=5) as resp:
            return resp.status == 200 and resp.read() == b"ok"
    except Exception as e:
        print(f"{label} health check failed: {e}")
        return False


def run() -> None:
    bad = 0
    for i in range(MAX_WAITS):
        ok = True
        if not health_ok(f"tick {i}"):
            bad += 1
            ok = False
            print(f"tick {i}: FAIL (consecutive fails={bad})")
        time.sleep(5)
    print("tick loop ended")
    print(json.dumps({"consecutive_fails": bad}, indent=2))


if __name__ == "__main__":
    run()
