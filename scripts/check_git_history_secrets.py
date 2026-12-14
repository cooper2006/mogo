#!/usr/bin/env python3
"""Detect real ``.env`` blobs containing secrets anywhere in Git history.

``check-secrets.sh --all`` only scans files in the current worktree; a secret
removed in a later commit is still reachable from ``git rev-list --objects --all``.
This check closes that gap:

- exact ``.env`` paths are inspected (``.env.example`` holds placeholders);
- blobs listed in ``git-history-secret-baseline.txt`` emit warnings only;
- any *new* leaked blob fails the job.

Secret values are never printed — only object SHA, path and assignment count.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

BASELINE = Path(__file__).with_name("git-history-secret-baseline.txt")

SECRET_KEY = re.compile(
    r"(?im)^\s*(?:export\s+)?"
    r"([A-Z0-9_]*(?:PASSWORD|SECRET|TOKEN|KEY)[A-Z0-9_]*)\s*=\s*(.*?)\s*$"
)
PLACEHOLDER = re.compile(
    r"^(?:changeme|change_me|your[_-]|xxx|placeholder|example|test|dummy|"
    r"<|none$|null$|true$|false$|\d{1,4}$|__|\$\{|[\"'])",
    re.I,
)


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], check=True, capture_output=True, text=True, errors="replace"
    ).stdout


def load_baseline() -> set[str]:
    if not BASELINE.exists():
        return set()
    return {
        line.split("#", 1)[0].strip()
        for line in BASELINE.read_text(encoding="utf-8").splitlines()
        if line.split("#", 1)[0].strip()
    }


def is_env_path(path: str) -> bool:
    return path == ".env" or path.endswith("/.env")


def secret_assignment_count(blob: str) -> int:
    count = 0
    for match in SECRET_KEY.finditer(blob):
        value = match.group(2).strip().strip("\"'")
        if len(value) >= 8 and not PLACEHOLDER.search(value):
            count += 1
    return count


def main() -> int:
    if git("rev-parse", "--is-inside-work-tree").strip() != "true":
        print("::error::Git history secret scan requires a Git worktree")
        return 1

    baseline = load_baseline()
    blobs: dict[str, set[str]] = {}
    for line in git("rev-list", "--objects", "--all").splitlines():
        parts = line.split(" ", 1)
        if len(parts) == 2 and is_env_path(parts[1]):
            blobs.setdefault(parts[0], set()).add(parts[1])

    known = 0
    new = 0
    for sha, paths in sorted(blobs.items()):
        blob = git("cat-file", "blob", sha)
        count = secret_assignment_count(blob)
        if count == 0:
            continue
        label = ",".join(sorted(paths))
        if sha in baseline:
            known += 1
            print(
                f"::warning::Known historical .env blob {sha} ({label}) has "
                f"{count} secret assignment(s); rotate credentials or rewrite "
                "history only with explicit approval"
            )
        else:
            new += 1
            print(
                f"::error::New historical .env blob {sha} ({label}) has "
                f"{count} secret assignment(s); remove it from Git history"
            )

    if known == 0 and new == 0:
        print("No .env blobs with secret assignments found in Git history.")
    print(f"Git history secret scan: known={known} new={new}")
    return 1 if new else 0


if __name__ == "__main__":
    sys.exit(main())
