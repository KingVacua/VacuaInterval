"""Fail when a test module sits outside the paths its workflow runs for.

A workflow that runs `unittest discover -s <dir> -p '<pattern>'` only sees a
commit when one of its trigger `paths` matches. A narrow filter can therefore
skip tests without any sign. This check reads each workflow, finds the test
modules its discover patterns match, and fails when a module is not inside the
workflow's own paths.

It reads the files as text and does not need a YAML library, so the free gate
can run it on the small image.

    python ops/hosted-gate/checks/paths.py
"""
from __future__ import annotations
import re
import sys
from pathlib import Path
from typing import List, Optional

ROOT = Path(__file__).resolve().parents[3]
FLOWS = ROOT / ".github" / "workflows"
DISCOVER = re.compile(r"unittest\s+discover\s+-s\s+(\S+)\s+-p\s+'([^']+)'")
QUOTED = re.compile(r"'([^']+)'|\"([^\"]+)\"")


def matches(pattern: str, path: str) -> bool:
    """True when a repo path is inside one trigger path."""
    pattern = pattern.strip().strip("'\"")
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
    """One pattern list per `paths:` key.

    None means the workflow always runs: it has no paths filter, or it uses
    paths-ignore, whose matches this small reader does not enumerate.
    """
    if "paths-ignore" in block:
        return None
    if "paths:" not in block:
        return None
    lists: List[List[str]] = []
    for chunk in block.split("paths:")[1:]:
        found = [a or b for a, b in QUOTED.findall(chunk)]
        lists.append([item for item in found if "/" in item or item == "**"])
    return lists


def resolve(directory: str) -> Optional[Path]:
    """Find the folder a discover run reads.

    Some workflows run from a workspace whose layout adds a leading folder, and
    some run after `cd` so the folder is a bare name. Try the full path, then
    each shorter tail of it, then a unique folder with that name.
    """
    parts = [part for part in directory.strip("/").split("/") if part]
    for start in range(len(parts)):
        candidate = ROOT.joinpath(*parts[start:])
        if candidate.is_dir():
            return candidate
    name = parts[-1] if parts else ""
    if not name:
        return None
    hits = [p for p in ROOT.rglob(name) if p.is_dir() and p.name == name and ".git" not in p.parts]
    return hits[0] if len(hits) == 1 else None


def problems() -> List[str]:
    out: List[str] = []
    for flow in sorted(FLOWS.glob("*.yml")):
        text = flow.read_text(encoding="utf-8")
        runs = DISCOVER.findall(text)
        if not runs:
            continue
        lists = trigger_paths(on_block(text))
        if lists is None:
            continue
        for directory, pattern in runs:
            folder = resolve(directory)
            if folder is None:
                continue  # no such folder here, so it holds no test module to skip
            for test in sorted(folder.rglob(pattern)):
                if not test.is_file():
                    continue
                path = test.relative_to(ROOT).as_posix()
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
