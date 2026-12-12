"""Warn when a document rewrite silently drops content.

A rewrite can cut a whole section and still look clean in review. This check
compares a document with its previous revision: it reports headings that
disappeared and a large drop in size. It warns; it never edits and never blocks
a push by itself. A person decides.
"""
from __future__ import annotations
import argparse
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional

DEFAULT_RATIO = 0.6


def headings(text: str) -> List[str]:
    """Markdown heading lines, in order, without trailing spaces."""
    return [line.rstrip() for line in text.splitlines() if line.lstrip().startswith("#")]


def size(text: str) -> int:
    return len(text.encode("utf-8"))


def compare(old_text: str, new_text: str, ratio: float = DEFAULT_RATIO) -> Dict[str, object]:
    """Compare two revisions of one document. Warnings do not raise."""
    old_heads, new_heads = headings(old_text), headings(new_text)
    dropped = [h for h in old_heads if h not in new_heads]
    old_size, new_size = size(old_text), size(new_text)
    kept = (new_size / old_size) if old_size else 1.0
    warnings = []
    if dropped:
        warnings.append("headings dropped: " + "; ".join(dropped))
    if old_size and kept < ratio:
        warnings.append(f"document fell to {kept:.0%} of its previous size")
    return {"ok": not warnings, "warnings": warnings, "dropped_headings": dropped,
            "old_bytes": old_size, "new_bytes": new_size, "ratio": round(kept, 3)}


def _git(repo: str, *args: str) -> bytes:
    return subprocess.check_output(["git", "-C", repo, *args], stderr=subprocess.DEVNULL, timeout=30)


def changed_docs(repo: str, base: str, head: str) -> List[str]:
    """Markdown files that differ between two revisions.

    A revision the local clone does not have (a shallow clone, or the null sha
    of a new branch) gives no list. A warning check must never stop a push.
    """
    if not base or not head or set(base) == {"0"} or set(head) == {"0"}:
        return []
    try:
        out = _git(repo, "diff", "--name-only", f"{base}..{head}", "--", "*.md").decode()
    except (subprocess.SubprocessError, OSError):
        return []
    return [line for line in out.splitlines() if line.strip()]


def check_repo(repo: str, base: str, head: str, ratio: float = DEFAULT_RATIO) -> List[Dict[str, object]]:
    """Check every changed document. Missing old or new files are skipped."""
    results = []
    for path in changed_docs(repo, base, head):
        try:
            old = _git(repo, "show", f"{base}:{path}").decode("utf-8")
            new = _git(repo, "show", f"{head}:{path}").decode("utf-8")
        except (subprocess.SubprocessError, UnicodeDecodeError):
            continue
        report = compare(old, new, ratio)
        report["path"] = path
        results.append(report)
    return results


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Warn when a document rewrite drops content.")
    parser.add_argument("--repo", default=".", help="repository root")
    parser.add_argument("--base", required=True, help="previous commit")
    parser.add_argument("--head", required=True, help="new commit")
    parser.add_argument("--ratio", type=float, default=DEFAULT_RATIO)
    args = parser.parse_args(argv)
    try:
        results = check_repo(args.repo, args.base, args.head, args.ratio)
    except (subprocess.SubprocessError, OSError):
        print("doc guard could not read the revisions")
        return 0
    bad = 0
    for r in results:
        if r["ok"]:
            continue
        bad += 1
        print(f"{r['path']}: " + " | ".join(r["warnings"]))
    print(f"doc guard checked {len(results)} changed document(s); {bad} warning(s).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
