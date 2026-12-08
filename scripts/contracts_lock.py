#!/usr/bin/env python3
"""Contract freeze tool.

    python scripts/contracts_lock.py check [--base origin/develop]
    python scripts/contracts_lock.py update --version 1.2.0 [--add path ...]

* check  : every frozen file must match the SHA-256 stored in contracts/contracts.lock.json.
           With --base, if any frozen hash differs from the base branch, the version must be bumped.
* update : recompute hashes, set a HIGHER version, optionally freeze more files.

Line endings are normalized (CRLF -> LF) so Windows and Linux produce the same hash.
Versioning: MAJOR = rename/remove/retype a field, MINOR = add a field/enum value, PATCH = comment/doc only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCK_REL = "contracts/contracts.lock.json"
LOCK = ROOT / LOCK_REL
HINT = (
    "If this change is intentional: bump the contract version and refresh the lock:\n"
    "    python scripts/contracts_lock.py update --version <new MAJOR.MINOR.PATCH>\n"
    "The PR will then require approval from the contract owners (see .github/CODEOWNERS)."
)


def sha256(path: Path) -> str:
    data = path.read_bytes().replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def parse_version(text: str) -> tuple[int, int, int]:
    parts = text.split(".")
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        raise ValueError(f"version must be MAJOR.MINOR.PATCH, got {text!r}")
    return int(parts[0]), int(parts[1]), int(parts[2])


def read_lock() -> dict:
    if not LOCK.is_file():
        return {"version": "0.0.0", "description": "", "frozen": {}, "pending": []}
    return json.loads(LOCK.read_text(encoding="utf-8-sig"))


def write_lock(lock: dict) -> None:
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    LOCK.write_text(json.dumps(lock, indent=2, sort_keys=False, ensure_ascii=True) + "\n", encoding="utf-8")


def base_lock(ref: str) -> dict | None:
    result = subprocess.run(
        ["git", "show", f"{ref}:{LOCK_REL}"], check=False, cwd=ROOT, capture_output=True, text=True
    )
    if result.returncode != 0:
        return None
    return json.loads(result.stdout.lstrip("\ufeff"))


def cmd_check(args: argparse.Namespace) -> int:
    lock = read_lock()
    errors: list[str] = []
    for rel, expected in sorted(lock["frozen"].items()):
        path = ROOT / rel
        if not path.is_file():
            errors.append(f"missing frozen file: {rel}")
        elif sha256(path) != expected:
            errors.append(f"frozen file changed: {rel}")
    if errors:
        print("CONTRACT CHECK FAILED")
        for err in errors:
            print(f"  - {err}")
        print(HINT)
        return 1

    if args.base:
        base = base_lock(args.base)
        if base is None:
            print(f"note: no lock file on {args.base}; skipping version-bump check")
        else:
            new_v, old_v = parse_version(lock["version"]), parse_version(base["version"])
            if new_v < old_v:
                print(f"CONTRACT CHECK FAILED: version went backwards ({base['version']} -> {lock['version']})")
                return 1
            if base["frozen"] != lock["frozen"] and new_v == old_v:
                print(f"CONTRACT CHECK FAILED: frozen contracts changed but version is still {lock['version']}")
                print(HINT)
                return 1
    print(f"contracts OK (version {lock['version']}, {len(lock['frozen'])} frozen file(s))")
    return 0


def cmd_update(args: argparse.Namespace) -> int:
    lock = read_lock()
    new_v, old_v = parse_version(args.version), parse_version(lock["version"])
    if new_v <= old_v:
        print(f"version must be higher than current {lock['version']}")
        return 1
    for rel in args.add or []:
        if not (ROOT / rel).is_file():
            print(f"cannot freeze, file not found: {rel}")
            return 1
        lock["frozen"].setdefault(rel, "")
    lock["pending"] = [p for p in lock.get("pending", []) if p.get("path") not in lock["frozen"]]
    for rel in list(lock["frozen"]):
        path = ROOT / rel
        if not path.is_file():
            print(f"frozen file missing: {rel}")
            return 1
        lock["frozen"][rel] = sha256(path)
    lock["frozen"] = dict(sorted(lock["frozen"].items()))
    lock["version"] = args.version
    write_lock(lock)
    print(f"lock updated to {args.version}: {len(lock['frozen'])} frozen file(s)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    check = sub.add_parser("check")
    check.add_argument("--base", help="git ref of the target branch, e.g. origin/develop")
    check.set_defaults(func=cmd_check)
    update = sub.add_parser("update")
    update.add_argument("--version", required=True)
    update.add_argument("--add", nargs="*", help="extra files to freeze")
    update.set_defaults(func=cmd_update)
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
