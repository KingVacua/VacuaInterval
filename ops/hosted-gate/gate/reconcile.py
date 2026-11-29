"""Re-queue same-repo PR heads that lack a live vacua/hosted-gate status (missed or orphaned runs)."""
import json
import logging
import queue
import re
import time
import urllib.request
from datetime import datetime, timezone

from gate import statuses

log = logging.getLogger("gate")
_SHA = re.compile(r"^[0-9a-f]{40}$")


def github_get(token):
    def get(path):
        req = urllib.request.Request(statuses.API + path, headers={
            "Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "vacua-hosted-gate"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.load(resp)
    return get


def needs_gate(entries, context, stale_after, now):
    """entries are newest-first; only the latest status for our context matters."""
    for entry in entries:
        if entry.get("context") != context:
            continue
        if entry.get("state") != "pending":
            return False
        created = datetime.fromisoformat(entry["created_at"].replace("Z", "+00:00"))
        return (now - created).total_seconds() >= stale_after
    return True


def unreported_heads(get, repo, context, stale_after, now):
    heads = []
    for pr in get(f"/repos/{repo}/pulls?state=open&per_page=100"):
        head = pr.get("head") or {}
        sha = head.get("sha", "")
        if (head.get("repo") or {}).get("full_name", "").lower() != repo.lower() or not _SHA.match(sha):
            continue  # forks and malformed SHAs never run here
        try:
            entries = get(f"/repos/{repo}/commits/{sha}/statuses?per_page=100")
        except Exception:
            log.exception("could not read statuses for %s", sha)
            continue
        if needs_gate(entries, context, stale_after, now):
            heads.append(sha)
    return heads


def sweep(gate, get, context, stale_after, now=None):
    now = now or datetime.now(timezone.utc)
    with gate.jobs.mutex:
        waiting = set(gate.jobs.queue)
    added = 0
    for sha in unreported_heads(get, gate.repo, context, stale_after, now):
        if sha in waiting:
            continue
        try:
            gate.jobs.put_nowait(sha)
        except queue.Full:
            break
        added += 1
    return added


def loop(gate, get, context, interval, stale_after, sleep=time.sleep, rounds=None):
    """First round runs at startup: the queue is empty, so any pending status is orphaned."""
    done = 0
    while rounds is None or done < rounds:
        try:
            sweep(gate, get, context, 0 if done == 0 else stale_after)
        except Exception:
            log.exception("sweep failed")
        done += 1
        sleep(interval)
