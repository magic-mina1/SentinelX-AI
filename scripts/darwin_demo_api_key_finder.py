"""Check whether .env has ANTHROPIC_API_KEY set (no value printed)."""

import re
import sys
from pathlib import Path

found = False
for path in (Path("apps/api/.env"), Path(".env")):
    if not path.exists():
        print(f"{path} does not exist")
        continue
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        m = re.match(r"\s*(ANTHROPIC_API_KEY)\s*=", line)
        if m:
            v = m.group(2).strip() if len(m.groups()) else m.group(0).split("=",1)[1].strip()
            print(f"{path}: ANTHROPIC_API_KEY is {'set' if v else 'empty'} (length {len(v)})")
            found = True
if not found:
    print("no ANTHROPIC_API_KEY line found in apps/api/.env or .env")
sys.exit(0)
