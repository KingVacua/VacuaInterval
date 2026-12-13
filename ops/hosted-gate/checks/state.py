"""Fail when the shared state page and the gate disagree on the command count.

The page tells every service how many commands the gate runs. When a command is
added or removed, the page must change in the same commit. This check reads the
count from render.yaml and the claim from the page, and fails when they differ.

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


def problems() -> List[str]:
    out: List[str] = []
    total = len(commands(GATE.read_text(encoding="utf-8")))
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
    return out


def main(argv=None) -> int:
    found = problems()
    for line in found:
        print(line)
    print(f"state check: {len(found)} problem(s)")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
