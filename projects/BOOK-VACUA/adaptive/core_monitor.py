"""Pure BOOK-VACUA revision monitoring. No network, writes, or code execution.
Consumes the existing automation.py FILE_REVISION_METADATA envelope.
Callers own durable baseline storage, polling, and authorization.
"""
import hashlib
import json
import re

MAX_SOURCES = 500
MAX_EDGES = 2000

def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True,
        separators=(",", ":"), ensure_ascii=True).encode()).hexdigest()

def _source(value):
    if type(value) is not str or len(value) > 512 or value.count(":") != 1:
        raise ValueError("Invalid source ID")
    ref, path = value.split(":")
    if "\\" in path or any(p in ("", ".", "..") for p in path.split("/")):
        raise ValueError("Invalid source path")
    exact = {"canon/BRAIN.md", "canon/BOOK-VACUA-TRUSTED-INJECTIONS.md"}
    if ref == "main" and (path in exact or path.startswith((
            "projects/BOOK-VACUA/", "contexts/BOOK-VACUA/", "handoffs/BOOK-VACUA/"))):
        if path.endswith((".md", ".json")):
            return
    if ref == "book-vacua/memory-bank" and path in {
            "BOOK_VACUA_SESSION_ANCHOR.md", "Book_of_Vacua_Perplexity_Session_Instructions.md"}:
        return
    raise PermissionError("Source outside authorized monitoring scope")

def _snapshot(value):
    if type(value) is not dict or type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise ValueError("Unsupported manifest version")
    if value.get("project_id") != "BOOK-VACUA" or value.get("kind") != "FILE_REVISION_METADATA":
        raise ValueError("Invalid manifest scope or kind")
    commits = value.get("source_commits")
    if type(commits) is not dict or "main" not in commits or len(commits) > 2:
        raise ValueError("Missing source commit receipt")
    for ref, revision in commits.items():
        if ref not in {"main", "book-vacua/memory-bank"} or type(revision) is not str or not re.fullmatch("[0-9a-f]{40}", revision):
            raise ValueError("Invalid source commit receipt")
    rows = value.get("manifest")
    if type(rows) is not list or len(rows) > MAX_SOURCES:
        raise ValueError("Manifest size limit")
    result = {}
    for row in rows:
        if type(row) is not dict or set(row) != {"source_id", "selected_content_blob_sha"}:
            raise ValueError("Invalid revision row")
        sid, revision = row["source_id"], row["selected_content_blob_sha"]
        _source(sid)
        if sid.split(":")[0] not in commits:
            raise ValueError("Source ref has no commit receipt")
        if sid in result or type(revision) is not str or not re.fullmatch("[0-9a-f]{40}", revision):
            raise ValueError("Duplicate or invalid revision")
        result[sid] = revision
    return result

def observe(previous, current, dependencies=None, *, tests_passed=False, baseline_missing=False):
    """dependencies maps dependent source IDs to prerequisite source IDs.
    Edges are caller-supplied evidence, not inferred semantic truth.
    tests_passed is a caller attestation, not authenticated test evidence.
    """
    if type(tests_passed) is not bool or type(baseline_missing) is not bool:
        raise ValueError("Invalid gate state")
    if baseline_missing:
        raise ValueError("Baseline recovery required; do not reset history")
    now = _snapshot(current)
    old = {} if previous is None else _snapshot(previous)
    universe = set(old) | set(now)
    graph = {} if dependencies is None else dependencies
    if type(graph) is not dict or len(graph) > MAX_SOURCES:
        raise ValueError("Dependency graph size limit")
    edges = 0
    reverse = {}
    for dependent, prerequisites in graph.items():
        _source(dependent)
        if dependent not in universe or type(prerequisites) is not list:
            raise ValueError("Unknown dependent or invalid dependency list")
        edges += len(prerequisites)
        if edges > MAX_EDGES:
            raise ValueError("Dependency edge limit")
        for prerequisite in prerequisites:
            _source(prerequisite)
            if prerequisite not in universe:
                raise ValueError("Unknown prerequisite")
            reverse.setdefault(prerequisite, set()).add(dependent)
    changes = []
    if previous is not None:
        for sid in sorted(universe):
            if old.get(sid) != now.get(sid):
                item = {"source_id": sid, "before": old.get(sid), "after": now.get(sid),
                        "event": "ADDED" if sid not in old else "REMOVED" if sid not in now else "CHANGED"}
                item["event_id"] = _digest(item)
                changes.append(item)
    affected = {item["source_id"] for item in changes}
    pending = list(affected)
    while pending:
        for dependent in reverse.get(pending.pop(), ()):
            if dependent not in affected:
                affected.add(dependent)
                pending.append(dependent)
    receipt = {"source_commits": current["source_commits"], "revisions": now}
    return {"schema_version": 1, "project_id": "BOOK-VACUA",
            "observation_id": _digest({"previous": previous, "current": current, "dependencies": graph}),
            "observation_kind": "FIRST_OBSERVATION" if previous is None else "SNAPSHOT_COMPARISON",
            "phase": "CHECKED" if tests_passed else "TESTS_PENDING_OR_FAILED",
            "source_receipt": receipt, "changes": changes,
            "reassessment_required": sorted(affected),
            "baseline_candidate_digest": _digest(receipt) if tests_passed else None,
            "baseline_advance_permitted": tests_passed,
            "baseline_persisted": False, "live_head_verified": False,
            "canon_modified": False, "external_effect": False}
