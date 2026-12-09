"""Re-queue same-repo PR heads that lack a live vacua/hosted-gate status (missed, orphaned or errored runs)."""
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


def _age(entry, now):
    created = datetime.fromisoformat(entry["created_at"].replace("Z", "+00:00"))
    return (now - created).total_seconds()


def needs_gate(entries, context, stale_after, now, retry_after=0, max_retries=0, tag=""):
    """entries are newest-first; only the latest status for our context matters.

    A stale pending is re-queued. An error (gate infrastructure failure) is re-queued after
    retry_after seconds while the head has had at most max_retries errors; max_retries=0 keeps
    errors final. A success or failure whose description lacks `tag` was written by an older
    gate build, so it is re-queued once to pick up the fix. Otherwise success and failure are
    never re-run.
    """
    ours = [entry for entry in entries if entry.get("context") == context]
    if not ours:
        return True
    latest = ours[0]
    if latest.get("state") == "pending":
        return _age(latest, now) >= stale_after
    if latest.get("state") == "error":
        errors = sum(1 for entry in ours if entry.get("state") == "error")
        return errors <= max_retries and _age(latest, now) >= retry_after
    if tag and not str(latest.get("description") or "").startswith(tag):
        return True
    return False


def unreported_heads(get, repo, context, stale_after, now, retry_after=0, max_retries=0, tag=""):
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
        if needs_gate(entries, context, stale_after, now, retry_after, max_retries, tag):
            heads.append(sha)
    return heads


def sweep(gate, get, context, stale_after, now=None, retry_after=0, max_retries=0, tag=""):
    now = now or datetime.now(timezone.utc)
    with gate.jobs.mutex:
        waiting = set(gate.jobs.queue)
    added = 0
    for sha in unreported_heads(get, gate.repo, context, stale_after, now, retry_after, max_retries, tag):
        if sha in waiting:
            continue
        try:
            gate.jobs.put_nowait(sha)
        except queue.Full:
            break
        added += 1
    return added


def loop(gate, get, context, interval, stale_after, sleep=time.sleep, rounds=None, retry_after=0, max_retries=0,
         tag=""):
    """First round runs at startup: the queue is empty, so any pending status is orphaned."""
    done = 0
    while rounds is None or done < rounds:
        try:
            sweep(gate, get, context, 0 if done == 0 else stale_after,
                  retry_after=retry_after, max_retries=max_retries, tag=tag)
        except Exception:
            log.exception("sweep failed")
        done += 1
        sleep(interval)
