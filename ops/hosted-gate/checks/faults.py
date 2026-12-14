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

1. ``contents: write`` outside the one reviewed writer.
2. ``git push`` outside that same writer.

    python ops/hosted-gate/checks/faults.py
"""
from __future__ import annotations
import re
import sys
from pathlib import Path
from typing import List

ROOT = Path(__file__).resolve().parents[3]
FLOWS = ROOT / ".github" / "workflows"
# Reviewed writers. A workflow is added here only after reading it, and the
# comment says exactly what it may write.
WRITERS = {
    "book-vacua-approved-repair.yml",  # reviewed: it only edits its own plan branch
    # reviewed: it only commits status/health.json, status/heal.json and
    # .github/keepalive.md on main, and only re-runs, enables or dispatches this
    # repository's own workflows. It reads no secret.
    "self-check.yml",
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
    sys.exit(main())
