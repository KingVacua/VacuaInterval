"""Fail when a test module sits outside the paths its workflow runs for.

A narrow filter can skip a test without a sign. This check finds the test files
each workflow's commands collect and fails when one is outside its paths. A
command it cannot read is reported, so a new style cannot hide a test.
"""
from __future__ import annotations
import fnmatch
import re
import sys
from pathlib import Path
from typing import List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
from commands import discover_runs, pytest_targets, unread  # noqa: E402 (same folder)

ROOT = Path(__file__).resolve().parents[3]
FLOWS = ROOT / ".github" / "workflows"
QUOTED = re.compile(r"'([^']+)'|\"([^\"]+)\"")
QUOTES = "'\""


def matches(pattern: str, path: str) -> bool:
    """True when a repo path is inside one trigger path."""
    pattern = pattern.strip().strip(QUOTES)
    if not pattern or pattern.startswith("!"):
        return False
    if pattern in ("**", "**/*"):
        return True
    if pattern.endswith("/**"):
        base = pattern[:-3]
        return path == base or path.startswith(base + "/")
    regex = re.escape(pattern).replace(r"\*\*", ".*").replace(r"\*", "[^/]*")
    return re.fullmatch(regex, path) is not None


def on_block(text: str) -> str:
    """The text of the `on:` key, up to the next top-level key."""
    match = re.search(r"^on:(.*?)(?=^[A-Za-z_]+:)", text, re.S | re.M)
    return match.group(1) if match else ""


def trigger_paths(block: str) -> Optional[List[List[str]]]:
    """One pattern list per `paths:` key. None means the workflow always runs."""
    if "paths-ignore" in block or "paths:" not in block:
        return None
    lists: List[List[str]] = []
    for chunk in block.split("paths:")[1:]:
        found = [a or b for a, b in QUOTED.findall(chunk)]
        lists.append([item for item in found if "/" in item or item == "**"])
    return lists


def resolve(target: str) -> Optional[Path]:
    """Find a folder or file named by a command.

    Some workflows run in a workspace with a leading folder; some run after
    `cd`. Try the full path, then each shorter tail, then a unique name.
    """
    parts = [part for part in target.strip("/").split("/") if part]
    for start in range(len(parts)):
        candidate = ROOT.joinpath(*parts[start:])
        if candidate.exists():
            return candidate
    name = parts[-1] if parts else ""
    if not name:
        return None
    hits = [p for p in ROOT.rglob(name) if p.name == name and ".git" not in p.parts]
    return hits[0] if len(hits) == 1 else None


def collected(target: Path) -> List[Path]:
    """Test files a pytest target collects."""
    if target.is_file():
        return [target]
    return [p for p in target.rglob("*")
            if p.is_file() and (fnmatch.fnmatch(p.name, "test_*.py")
                                or fnmatch.fnmatch(p.name, "*_test.py"))]


def problems() -> List[str]:
    out: List[str] = []
    for flow in sorted(FLOWS.glob("*.yml")):
        text = flow.read_text(encoding="utf-8")
        for line in unread(text):
            out.append(f"{flow.name}: cannot read test command: {line}")
        found: List[Path] = []
        for folder, pattern in discover_runs(text):
            place = resolve(folder)
            if place is not None and place.is_dir():
                found.extend(sorted(place.rglob(pattern)))
        for targets in pytest_targets(text):
            for target in targets:
                place = resolve(target)
                if place is not None:
                    found.extend(collected(place))
        lists = trigger_paths(on_block(text)) if found else None
        if lists is None:
            continue
        seen = set()
        for test in found:
            if not test.is_file() or ".git" in test.parts:
                continue
            path = test.relative_to(ROOT).as_posix()
            if path in seen:
                continue
            seen.add(path)
            for patterns in lists:
                if not any(matches(p, path) for p in patterns):
                    out.append(f"{flow.name}: {path} is outside its paths filter")
                    break
    return out


def main(argv=None) -> int:
    found = problems()
    for line in found:
        print(line)
    print(f"path check: {len(found)} problem(s)")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
