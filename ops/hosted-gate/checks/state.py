"""Fail when the shared state page or the runbook disagrees with the gate.

Three files describe the same gate: render.yaml runs it, SYSTEM-STATE.md tells
every service how many commands it has, and RUNBOOK.md shows the status text and
the hand-run list. This check reads the count from render.yaml and fails when
the page or the runbook states a different number, or when the runbook leaves a
check out of its hand-run list.

    python ops/hosted-gate/checks/state.py
"""
from __future__ import annotations
import json
import re
import sys
from pathlib import Path
from typing import List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[3]
GATE = ROOT / "ops" / "hosted-gate" / "render.yaml"
PAGE = ROOT / "ops" / "SYSTEM-STATE.md"
RUNBOOK = ROOT / "ops" / "hosted-gate" / "RUNBOOK.md"
WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
         "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}


def commands(text: str) -> List[dict]:
    """The gate command list, read from the render blueprint."""
    chunk = text.split("GATE_COMMANDS", 1)[1].split("value: >-", 1)[1]
    chunk = chunk.split("\n      - key:", 1)[0]
    return json.loads(" ".join(line.strip() for line in chunk.splitlines() if line.strip()))


def claimed(page: str) -> Optional[int]:
    """The number of gate commands the page states."""
    match = re.search(r"\b(\d+|" + "|".join(WORDS) + r")\s+gate commands\b", page, re.I)
    if not match:
        return None
    value = match.group(1).lower()
    return int(value) if value.isdigit() else WORDS[value]


def example(page: str) -> Optional[Tuple[int, int]]:
    """The (passed, skipped) example the page states."""
    match = re.search(r"(\d+)\s+command\(s\) passed,\s*(\d+)\s+skipped", page)
    return (int(match.group(1)), int(match.group(2))) if match else None


def status_count(runbook: str) -> Optional[int]:
    """The count in the runbook's full-pass status text."""
    match = re.search(r"\[gate-v2\]\s*(\d+)\s+command\(s\) passed", runbook)
    return int(match.group(1)) if match else None


def skip_example(runbook: str) -> Optional[Tuple[int, int]]:
    """The (passed, skipped) status text the runbook shows for a short commit."""
    match = re.search(r"\[gate-v2\]\s*(\d+)\s+command\(s\) passed,\s*(\d+)\s+skipped", runbook)
    return (int(match.group(1)), int(match.group(2))) if match else None


def check_scripts(cmds: List[dict]) -> List[str]:
    """Every check script the gate runs, in order."""
    out: List[str] = []
    for entry in cmds:
        cmd = entry.get("cmd") if isinstance(entry, dict) else entry
        if not isinstance(cmd, list):
            continue
        for part in cmd:
            if isinstance(part, str) and part.startswith("ops/hosted-gate/checks/") and part.endswith(".py"):
                out.append(part)
    return out


def problems() -> List[str]:
    out: List[str] = []
    cmds = commands(GATE.read_text(encoding="utf-8"))
    total = len(cmds)

    page = PAGE.read_text(encoding="utf-8")
    stated = claimed(page)
    if stated is None:
        out.append("ops/SYSTEM-STATE.md: no '<number> gate commands' claim")
    elif stated != total:
        out.append(f"ops/SYSTEM-STATE.md says {stated} gate commands; render.yaml has {total}")
    shown = example(page)
    if shown is None:
        out.append("ops/SYSTEM-STATE.md: no 'N command(s) passed, M skipped' example")
    elif sum(shown) != total:
        out.append(f"ops/SYSTEM-STATE.md example adds up to {sum(shown)}; render.yaml has {total}")

    runbook = RUNBOOK.read_text(encoding="utf-8")
    full = status_count(runbook)
    if full is None:
        out.append("ops/hosted-gate/RUNBOOK.md: no '[gate-v2] N command(s) passed' line")
    elif full != total:
        out.append(f"ops/hosted-gate/RUNBOOK.md says {full} command(s) passed; render.yaml has {total}")
    short = skip_example(runbook)
    if short is None:
        out.append("ops/hosted-gate/RUNBOOK.md: no '[gate-v2] N command(s) passed, M skipped' line")
    elif sum(short) != total:
        out.append(f"ops/hosted-gate/RUNBOOK.md skip example adds up to {sum(short)}; render.yaml has {total}")
    for script in check_scripts(cmds):
        if script not in runbook:
            out.append(f"ops/hosted-gate/RUNBOOK.md hand-run list is missing {script}")
    return out


def main(argv=None) -> int:
    found = problems()
    for line in found:
        print(line)
    print(f"state check: {len(found)} problem(s)")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
