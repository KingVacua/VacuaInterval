#!/usr/bin/env python3
"""Portable, read-only production evidence validator. No network or canon writes.

PASS is an attributed recorded review, not a cryptographic identity assertion.
Hashes detect drift only; this program cannot judge likeness or story quality.
"""
import argparse
import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

STAGES = ("Script", "Thumbnails", "Art", "Lettering", "QA", "Release")
GATES = ("story", "layout", "art", "lettering", "phone", "readers", "rights", "release")
STAGE_GATES = {
    "Script": (),
    "Thumbnails": ("story",),
    "Art": ("story", "layout"),
    "Lettering": ("story", "layout", "art"),
    "QA": ("story", "layout", "art", "lettering"),
    "Release": GATES,
}
FILES_REQUIRED = ("START-HERE.md", "MANAGER.md", "CHAPTER-01-SCRIPT.md",
                  "STORY-ENGINEERING.md", "CHARACTER-MODELS.md",
                  "LETTERING-STYLE.md", "PUBLISHING-SPEC.md",
                  "SCENE-LOCKS-WORKING.md", "source-manifest.json")


def safe_file(root, name):
    """Reject traversal, absolute paths, symlink escapes and LFS placeholders."""
    if not isinstance(name, str) or not name or Path(name).is_absolute():
        raise ValueError("invalid relative path")
    path = (root / name).resolve()
    if not path.is_relative_to(root.resolve()) or not path.is_file():
        raise ValueError("missing or out-of-scope file: " + name)
    if path.read_bytes().startswith(b"version https://git-lfs.github.com/spec/v1"):
        raise ValueError("unhydrated LFS file: " + name)
    return path


def digest(root, name):
    return hashlib.sha256(safe_file(root, name).read_bytes()).hexdigest()


def revision(root, page):
    """Coarse, conservative fingerprint: every listed dependency changes gates."""
    values = {name: digest(root, name) for name in sorted(page["inputs"])}
    return hashlib.sha256(json.dumps(values, sort_keys=True).encode()).hexdigest()


def gate_state(root, page, gate, fingerprint):
    entry = page.get("gates", {}).get(gate, {})
    status = entry.get("status", "NOT_CHECKED")
    if status not in ("NOT_CHECKED", "FAIL", "STALE", "PASS"):
        return "FAIL", "invalid gate status"
    if status != "PASS":
        return status, entry.get("reason", "no recorded passing review")
    if entry.get("input_revision") != fingerprint:
        return "STALE", "input revision differs"
    if not entry.get("reviewer") or not entry.get("reviewed_at") or not entry.get("evidence"):
        return "FAIL", "PASS lacks attributed review evidence"
    try:
        when = datetime.fromisoformat(entry["reviewed_at"])
        if when.tzinfo is None or when > datetime.now(timezone.utc):
            raise ValueError("review timestamp must be timezone-aware and not future")
        evidence = entry["evidence"]
        if digest(root, evidence["path"]) != evidence["sha256"]:
            return "STALE", "review evidence changed"
        if gate == "release":
            receipt = json.loads(safe_file(root, evidence["path"]).read_text())
            if receipt.get("authority") != "Vacua" or not receipt.get("approval_reference"):
                return "FAIL", "release lacks attributable Vacua approval"
            if not receipt.get("destination") or not receipt.get("artifacts"):
                return "FAIL", "release lacks destination or exact artifacts"
            for artifact in receipt["artifacts"]:
                if digest(root, artifact["path"]) != artifact["sha256"]:
                    return "STALE", "approved release artifact changed"
    except (ValueError, KeyError, TypeError, OSError):
        return "FAIL", "invalid or missing review evidence"
    return "PASS", "recorded evidence matches; quality and identity not machine-certified"


def graph_errors(pages):
    ids = [p.get("id") for p in pages]
    errors = []
    if len(set(ids)) != len(ids):
        errors.append("duplicate page IDs")
    graph = {p.get("id"): p.get("depends_on", []) for p in pages}
    active, seen = set(), set()

    def visit(node):
        if node in active:
            raise ValueError("cyclic page dependency")
        if node in seen:
            return
        if node not in graph:
            raise ValueError("unknown page dependency: " + str(node))
        active.add(node)
        for dep in graph[node]:
            visit(dep)
        active.remove(node)
        seen.add(node)

    try:
        for node in graph:
            visit(node)
    except ValueError as exc:
        errors.append(str(exc))
    return errors


def validate(root, plan):
    errors = []
    for name in FILES_REQUIRED:
        try:
            safe_file(root, name)
        except ValueError as exc:
            errors.append(str(exc))
    pages = plan.get("pages", [])
    errors.extend(graph_errors(pages))
    if len(pages) != 10:
        errors.append("Chapter One requires ten page records")
    expected = [f"C01-P{i:02d}" for i in range(1, 11)]
    if [p.get("id") for p in pages] != expected:
        errors.append("page IDs/order must be C01-P01 through C01-P10")
    wip = sum(p.get("stage") in ("Art", "Lettering") for p in pages)
    if wip > 2:
        errors.append("art/lettering WIP exceeds two pages")
    reports = []
    for page in pages:
        if page.get("stage") not in STAGES:
            errors.append(f"{page.get('id')}: invalid stage")
        try:
            if not page.get("inputs") or "CHAPTER-01-SCRIPT.md" not in page["inputs"]:
                raise ValueError("missing script dependency")
            fp = revision(root, page)
            states = {g: dict(zip(("status", "reason"), gate_state(root, page, g, fp)))
                      for g in GATES}
        except (ValueError, KeyError, TypeError) as exc:
            errors.append(f"{page.get('id')}: {exc}")
            fp = None
            states = {g: {"status": "FAIL", "reason": "missing inputs"} for g in GATES}
        permitted = "Script"
        for stage in STAGES[1:]:
            if all(states[g]["status"] == "PASS" for g in STAGE_GATES[stage]):
                permitted = stage
            else:
                break
        if page.get("stage") in STAGES and STAGES.index(page["stage"]) > STAGES.index(permitted):
            errors.append(f"{page['id']}: recorded stage exceeds evidence")
        reports.append({"id": page["id"], "recorded_stage": page.get("stage"),
                        "permitted_stage": permitted, "input_revision": fp,
                        "gates": states,
                        "next_action": page.get("next_action"),
                        "release_ready": all(s["status"] == "PASS" for s in states.values())})
    counts = Counter(s["status"] for p in reports for s in p["gates"].values())
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "scope": "BOOK-VACUA production-v1, not canon or platform release",
        "structural_validation": "PASS" if not errors else "FAIL",
        "errors": errors, "pages": reports, "gate_counts": dict(counts),
        "release_ready": not errors and len(reports) == 10 and all(p["release_ready"] for p in reports),
        "limits": ["Hash integrity does not establish truth, authorship or quality.",
                   "No external reviewer, approval authority or real platform upload is simulated.",
                   "Board is a coordination mirror; this tool neither updates it nor enforces access.",
                   "Inputs are coarse file-level dependencies; changes can stale multiple pages."],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--plan", default="production-plan.json")
    parser.add_argument("--output", default=None)
    args = parser.parse_args()
    root = args.root.resolve()
    try:
        plan = json.loads(safe_file(root, args.plan).read_text())
        report = validate(root, plan)
    except (ValueError, KeyError, TypeError, OSError) as exc:
        report = {"structural_validation": "FAIL", "release_ready": False, "errors": [str(exc)]}
    content = json.dumps(report, indent=2) + "\n"
    if args.output:
        target = (root / args.output).resolve()
        if not target.is_relative_to(root):
            raise SystemExit("output outside root")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content)
    print(content)
    raise SystemExit(0 if report["structural_validation"] == "PASS" else 1)


if __name__ == "__main__":
    main()
