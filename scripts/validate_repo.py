#!/usr/bin/env python3
"""Repository hygiene checks (run locally: python scripts/validate_repo.py).

* no tracked .env files (only .env.example)
* required files exist
* every tracked *.json / *.yml / *.yaml parses
* no obvious secrets in tracked text files (this repo is PUBLIC)
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REQUIRED = [".gitignore", ".env.example"]
RECOMMENDED = ["SECURITY.md", "README.md"]
SECRET_PATTERNS = {
    "private key": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----"),
    "AWS access key": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "GitHub token": re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b"),
    "API key (sk-...)": re.compile(r"\bsk-[A-Za-z0-9_-]{24,}\b"),
}
SELF = "scripts/validate_repo.py"


def tracked_files() -> list[str]:
    out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    return [line for line in out.splitlines() if line]


def main() -> int:
    errors: list[str] = []
    files = tracked_files()

    for rel in files:
        name = Path(rel).name
        if (name == ".env" or name.startswith(".env.")) and name != ".env.example":
            errors.append(f"tracked env file: {rel}")

    for rel in REQUIRED:
        if rel not in files:
            errors.append(f"required file missing: {rel}")
    for rel in RECOMMENDED:
        if rel not in files:
            print(f"warning: recommended file missing: {rel}")

    try:
        import yaml  # type: ignore
    except ImportError:
        yaml = None
        print("note: PyYAML not installed, skipping YAML validation")

    for rel in files:
        path = ROOT / rel
        if not path.is_file() or path.stat().st_size > 1_000_000:
            continue
        suffix = path.suffix.lower()
        text = None
        if suffix in {".json", ".yml", ".yaml", ".md", ".py", ".txt", ".toml", ".ts", ".tsx", ".js", ".sql", ".env", ".example", ""}:
            try:
                text = path.read_text(encoding="utf-8-sig")
            except (UnicodeDecodeError, OSError):
                text = None
        if text is None:
            continue
        if suffix == ".json":
            try:
                json.loads(text)
            except json.JSONDecodeError as exc:
                errors.append(f"invalid JSON: {rel} ({exc})")
        elif suffix in {".yml", ".yaml"} and yaml is not None:
            try:
                list(yaml.safe_load_all(text))
            except yaml.YAMLError as exc:
                errors.append(f"invalid YAML: {rel} ({str(exc).splitlines()[0]})")
        if rel != SELF:
            for label, pattern in SECRET_PATTERNS.items():
                if pattern.search(text):
                    errors.append(f"possible secret ({label}) in: {rel}")

    if errors:
        print("REPO VALIDATION FAILED")
        for err in errors:
            print(f"  - {err}")
        return 1
    print(f"repo validation OK ({len(files)} tracked files)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
