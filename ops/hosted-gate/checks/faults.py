"""Fail when our own automation could hurt the repository.

The repository is changed by machines, not only by people. A mistake in a
workflow can corrupt a branch, publish a secret, or run code from a fork with
our token. This check reads the workflows as text and fails on six known ways
that happens:

1. ``pull_request_target``: runs with our token on code from a fork.
2. an action that is not pinned to a full commit sha.
3. ``${{ ... }}`` pasted into a ``run:`` line: script injection.
4. ``permissions: write-all``.
5. ``contents: write`` outside the one reviewed workflow that needs it.
6. ``git push`` outside that same workflow.

    python ops/hosted-gate/checks/faults.py
"""
from __future__ import annotations
import re
import sys
from pathlib import Path
from typing import List

ROOT = Path(__file__).resolve().parents[3]
FLOWS = ROOT / ".github" / "workflows"
WRITERS = {"book-vacua-approved-repair.yml"}  # reviewed: it only edits its own plan branch
USES = re.compile(r"uses:\s*(\S+)")
SHA = re.compile(r"[0-9a-f]{40}")
WRITE_SCOPE = re.compile(r"^\s+([a-z-]+):\s*write\s*$", re.M)
WRITE_ALL = re.compile(r"permissions:\s*write-all")


def faults(name: str, text: str) -> List[str]:
    """Every problem in one workflow."""
    out = []
    if "pull_request_target" in text:
        out.append(f"{name}: pull_request_target runs on fork code with our token")
    for match in USES.finditer(text):
        value = match.group(1)
        if value.startswith("./") or value.startswith("docker://"):
            continue
        ref = value.rsplit("@", 1)[-1]
        if not SHA.fullmatch(ref):
            out.append(f"{name}: action is not pinned to a full sha: {value}")
    for line in text.splitlines():
        if "run:" in line and "${{ " in line:
            out.append(f"{name}: expression inside a run line: {line.strip()[:70]}")
        if "git push" in line and name not in WRITERS:
            out.append(f"{name}: git push outside the reviewed writer")
    if WRITE_ALL.search(text):
        out.append(f"{name}: permissions: write-all")
    for scope in WRITE_SCOPE.findall(text):
        if scope == "contents" and name not in WRITERS:
            out.append(f"{name}: contents: write outside the reviewed writer")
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
