#!/usr/bin/env python3
"""Local ledger for the Canon Bridge.

The tool records content hashes, editions and read grants for one project. It never writes
canon. Only the sovereign key on chain can promote an edition.

Standard library only. The ledger is JSON. Nothing here sends a transaction.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path, PurePosixPath

PROJECT = "BOOK-VACUA"
ALLOWED_PREFIXES = (
    "canon/",
    "projects/BOOK-VACUA/",
    "contexts/BOOK-VACUA/",
    "records/",
)
ARTIFACT_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
SESSION_RE = re.compile(r"^0x[0-9a-fA-F]{40}$")
HASH_RE = re.compile(r"^0x[0-9a-f]{64}$")
MAX_TTL_HOURS = 720  # 30 days, the same ceiling as the contract
DEFAULT_LEDGER = Path(__file__).with_name("ledger.json")


class Refused(Exception):
    """A rule of the constitution blocks the action."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _sha256_bytes(data: bytes) -> str:
    return "0x" + hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return _sha256_bytes(path.read_bytes())


def load_ledger(path: Path, project: str = PROJECT) -> dict:
    if not path.exists():
        return {"version": 1, "project": project, "artifacts": {}}
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("project") != project:
        raise Refused(f"ledger project is {data.get('project')!r}, not {project!r}")
    data.setdefault("artifacts", {})
    return data


def save_ledger(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def check_repo_path(value: str) -> str:
    p = PurePosixPath(value)
    if p.is_absolute() or ".." in p.parts or not p.parts:
        raise Refused("repository path must be relative and must not contain '..'")
    text = p.as_posix()
    if not any(text.startswith(prefix) for prefix in ALLOWED_PREFIXES):
        raise Refused(
            "repository path must start with one of: " + ", ".join(ALLOWED_PREFIXES)
        )
    return text


def check_artifact(value: str) -> str:
    if not ARTIFACT_RE.match(value):
        raise Refused("artifact id must be lowercase letters, digits and '-' (max 64)")
    return value


def last_edition(artifact: dict) -> dict | None:
    editions = artifact.get("editions", [])
    return editions[-1] if editions else None


def _latest(artifact: dict) -> dict:
    edition = last_edition(artifact)
    if edition is None:
        raise Refused("artifact has no edition")
    return edition


def cmd_hash(args) -> int:
    path = Path(args.file)
    if not path.is_file():
        raise Refused(f"file not found: {path}")
    print(sha256_file(path))
    return 0


def cmd_lock(args) -> int:
    path = Path(args.ledger)
    ledger = load_ledger(path)
    artifact_id = check_artifact(args.artifact)
    repo_path = check_repo_path(args.repo_path)

    source = Path(args.file)
    if not source.is_file():
        raise Refused(f"file not found: {source}")
    content_hash = sha256_file(source)

    artifact = ledger["artifacts"].setdefault(artifact_id, {"editions": [], "grants": []})
    previous = last_edition(artifact)
    if previous is None:
        revision = 1
        parent = "0x" + "0" * 64
        if args.revision not in (None, 1):
            raise Refused("the first edition must be revision 1")
        if args.parent and args.parent != parent:
            raise Refused("the first edition has no parent")
    else:
        if previous.get("status") == "RETIRED":
            raise Refused("artifact is retired")
        revision = previous["revision"] + 1
        parent = previous["content_hash"]
        if args.revision is not None and args.revision != revision:
            raise Refused(f"next revision is {revision}")
        if args.parent is not None and args.parent != parent:
            raise Refused(f"parent must be the previous hash ({parent})")

    for edition in artifact["editions"]:
        if edition["content_hash"] == content_hash:
            raise Refused("this content hash is already recorded")

    record = {
        "revision": revision,
        "content_hash": content_hash,
        "parent_hash": parent,
        "status": "OPEN",
        "uri": repo_path,
        "file": str(source),
        "recorded_at": _now(),
    }
    artifact["editions"].append(record)
    save_ledger(path, ledger)
    print(json.dumps(record, indent=2))
    return 0


def cmd_grant(args) -> int:
    path = Path(args.ledger)
    ledger = load_ledger(path)
    artifact_id = check_artifact(args.artifact)
    if not SESSION_RE.match(args.session):
        raise Refused("session must be a 0x-prefixed 20-byte address")
    if not 1 <= args.ttl_hours <= MAX_TTL_HOURS:
        raise Refused(f"ttl-hours must be between 1 and {MAX_TTL_HOURS}")

    artifact = ledger["artifacts"].get(artifact_id)
    if artifact is None:
        raise Refused("unknown artifact")
    edition = _latest(artifact)
    if edition.get("status") == "RETIRED":
        raise Refused("artifact is retired")

    expiry = datetime.now(timezone.utc) + timedelta(hours=args.ttl_hours)
    seed = f"{artifact_id}|{args.session}|{expiry.isoformat()}|{_now()}"
    grant_id = "0x" + hashlib.sha256(seed.encode()).hexdigest()
    record = {
        "grant_id": grant_id,
        "session": args.session,
        "expiry": expiry.isoformat(timespec="seconds"),
        "status": edition["status"],
        "content_hash": edition["content_hash"],
        "open": True,
        "proposal_hash": None,
    }
    artifact.setdefault("grants", []).append(record)
    save_ledger(path, ledger)
    print(json.dumps(record, indent=2))
    return 0


def _find_grant(ledger: dict, grant_id: str) -> tuple[dict, dict]:
    if not HASH_RE.match(grant_id):
        raise Refused("grant id must be a 0x-prefixed 32-byte hash")
    for artifact in ledger["artifacts"].values():
        for grant in artifact.get("grants", []):
            if grant["grant_id"] == grant_id:
                return artifact, grant
    raise Refused("unknown grant")


def cmd_burn(args) -> int:
    path = Path(args.ledger)
    ledger = load_ledger(path)
    _, grant = _find_grant(ledger, args.grant)
    if not grant.get("open"):
        raise Refused("grant is already closed")
    if args.proposal_hash is not None and not HASH_RE.match(args.proposal_hash):
        raise Refused("proposal hash must be a 0x-prefixed 32-byte hash")
    grant["open"] = False
    grant["proposal_hash"] = args.proposal_hash
    save_ledger(path, ledger)
    print(json.dumps(grant, indent=2))
    return 0


def _resolve_source(record: dict, ledger_path: Path) -> Path | None:
    """Find the recorded file. A checkout lives at another path, so try the repository path."""
    stored = Path(record.get("file", ""))
    if stored.is_file():
        return stored
    uri = record.get("uri")
    if not uri:
        return None
    bases = (Path.cwd(), *Path.cwd().parents, ledger_path.parent, *ledger_path.parent.parents)
    for base in bases:
        candidate = base / uri
        if candidate.is_file():
            return candidate
    return None


def _git_blob(ref: str, repo_path: str) -> bytes:
    """Read one file from a commit, so the check does not use the working tree."""
    done = subprocess.run(
        ["git", "cat-file", "blob", f"{ref}:{repo_path}"],
        capture_output=True,
    )
    if done.returncode != 0:
        raise Refused(f"{repo_path} is missing at {ref}")
    return done.stdout


def _ledger_in_ref(ref: str, value: str) -> dict:
    """Read the ledger from a commit, so the check does not use the disk."""
    path = Path(value)
    if path.is_absolute():
        try:
            value = path.relative_to(Path.cwd()).as_posix()
        except ValueError as exc:
            raise Refused("with --ref, --ledger must be inside the current directory") from exc
    return json.loads(_git_blob(ref, value).decode("utf-8"))


def _content_problem(artifact_id: str, edition: dict, ref: str | None, ledger_path: Path) -> str | None:
    """Return a problem text, or None when the recorded file still matches."""
    if ref is not None:
        try:
            current = _sha256_bytes(_git_blob(ref, edition["uri"]))
        except Refused as exc:
            return f"{artifact_id}: {exc}"
    else:
        source = _resolve_source(edition, ledger_path)
        if source is None:
            return f"{artifact_id}: file missing: {edition['file']}"
        current = sha256_file(source)
    if current != edition["content_hash"]:
        return f"{artifact_id}: file hash changed since revision {edition['revision']}"
    return None


def cmd_verify(args) -> int:
    path = Path(args.ledger)
    ref = args.ref
    ledger = _ledger_in_ref(ref, args.ledger) if ref is not None else load_ledger(path)
    problems: list[str] = []
    if ledger.get("project") != PROJECT:
        problems.append("project is not BOOK-VACUA")

    for artifact_id, artifact in sorted(ledger["artifacts"].items()):
        editions = artifact.get("editions", [])
        if not editions:
            problems.append(f"{artifact_id}: no editions")
            continue
        for i, edition in enumerate(editions, start=1):
            if edition.get("revision") != i:
                problems.append(f"{artifact_id}: revision {edition.get('revision')} at position {i}")
            if i > 1 and edition.get("parent_hash") != editions[i - 2]["content_hash"]:
                problems.append(f"{artifact_id}: revision {i} parent hash does not match")
        latest = editions[-1]
        problem = _content_problem(artifact_id, latest, ref, path)
        if problem:
            problems.append(problem)

        open_grants = [g for g in artifact.get("grants", []) if g.get("open")]
        if latest.get("status") == "RETIRED" and open_grants:
            problems.append(f"{artifact_id}: retired but {len(open_grants)} grant(s) open")
        for grant in open_grants:
            if grant["content_hash"] != latest["content_hash"]:
                problems.append(f"{artifact_id}: grant {grant['grant_id']} has an old hash")
            expiry = datetime.fromisoformat(grant["expiry"])
            if expiry <= datetime.now(timezone.utc):
                problems.append(f"{artifact_id}: grant {grant['grant_id']} expired")

    if problems:
        for problem in problems:
            print(f"FAIL {problem}", file=sys.stderr)
        return 1
    where = f" at {ref}" if ref is not None else ""
    print(f"OK: hashes, hash chain, editions and grants agree{where}")
    return 0


def cmd_status(args) -> int:
    path = Path(args.ledger)
    ledger = load_ledger(path)
    out = {"project": ledger["project"], "artifacts": {}}
    for artifact_id, artifact in sorted(ledger["artifacts"].items()):
        editions = artifact.get("editions", [])
        grants = artifact.get("grants", [])
        out["artifacts"][artifact_id] = {
            "editions": len(editions),
            "latest_revision": editions[-1]["revision"] if editions else 0,
            "status": editions[-1]["status"] if editions else "NONE",
            "open_grants": sum(1 for g in grants if g.get("open")),
            "grants": len(grants),
        }
    print(json.dumps(out, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="canon_bridge", description="Canon Bridge local ledger")
    parser.add_argument("--ledger", default=str(DEFAULT_LEDGER), help="path to the JSON ledger")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("hash", help="print the SHA-256 hash of a file")
    p.add_argument("file")
    p.set_defaults(func=cmd_hash)

    p = sub.add_parser("lock", help="record a new edition that already exists in the repository")
    p.add_argument("--artifact", required=True)
    p.add_argument("--file", required=True, help="local file to hash")
    p.add_argument("--repo-path", required=True, help="path in the repository")
    p.add_argument("--revision", type=int)
    p.add_argument("--parent")
    p.set_defaults(func=cmd_lock)

    p = sub.add_parser("grant", help="record a read grant for one session")
    p.add_argument("--artifact", required=True)
    p.add_argument("--session", required=True)
    p.add_argument("--ttl-hours", type=int, default=24)
    p.set_defaults(func=cmd_grant)

    p = sub.add_parser("burn", help="close a grant and optionally return a proposal hash")
    p.add_argument("--grant", required=True)
    p.add_argument("--proposal-hash")
    p.set_defaults(func=cmd_burn)

    p = sub.add_parser("verify", help="re-hash files and check the ledger")
    p.add_argument("--ref", help="check the ledger and the files at this commit, not on disk")
    p.set_defaults(func=cmd_verify)

    p = sub.add_parser("status", help="print a short ledger summary")
    p.set_defaults(func=cmd_status)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except Refused as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
