"""Fail when a workflow could write to the repository without review.

Two other checks already cover the common workflow faults:

- ``ecosystem/lint_workflows.py``: fork trigger, unpinned action, missing
  timeout or permissions.
- ``projects/BOOK-VACUA/security_audit/audit.py``: risky trigger, write
  permissions, expression in a shell line.

Both fail the build today. The lint job exits 1 with ``--strict``, or when the
registry mode is ``enforce``. The security audit exits 1 on a HIGH finding, and
the coordinated CI lane runs it for every workflow change.

This check keeps only the two rules that no other check makes:

1. ``contents: write`` outside the reviewed writers.
2. ``git push`` outside the reviewed writers.

    python ops/hosted-gate/checks/faults.py
"""
from __future__ import annotations
import re
import sys
from pathlib import Path
from typing import List

ROOT = Path(__file__).resolve().parents[3]
FLOWS = ROOT / ".github" / "workflows"
WRITERS = {
    # Owner-only manual dispatch from the repository owner. It applies a reviewed
    # repair plan directly to main through the GitHub API and uploads a receipt.
    "book-vacua-approved-repair.yml",
    # It commits its own status/health.json and its own keepalive line to main,
    # with its own token. It touches no other file and no other repository.
    "self-check.yml",
    # It commits only its own status/heal.json cooldown state to main with its
    # own token. It touches no other file and no other repository.
    "heal-schedules.yml",
}
WRITE_SCOPE = re.compile(r"^\s+([a-z-]+):\s*write\s*$", re.M)


def faults(name: str, text: str) -> List[str]:
    """Every problem in one workflow."""
    out = []
    for scope in WRITE_SCOPE.findall(text):
        if scope == "contents" and name not in WRITERS:
            out.append(f"{name}: contents: write outside the reviewed writer")
    for line in text.splitlines():
        if "git push" in line and name not in WRITERS:
            out.append(f"{name}: git push outside the reviewed writer")
    return out


def problems() -> List[str]:
    out: List[str] = []
    for flow in sorted(FLOWS.glob("*.yml")):
        out.extend(faults(flow.name, flow.read_text(encoding="utf-8")))
    return out


def main(argv=None) -> int:
    found = problems()
    for line in found:
        print(line)
    print(f"fault check: {len(found)} problem(s)")
    return 1 if found else 0


if __name__ == "__main__":
    raise SystemExit(main())
