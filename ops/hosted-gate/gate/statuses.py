"""Set commit statuses via the GitHub REST API (stdlib only)."""
import json
import re
import time
import urllib.error
import urllib.request

API = "https://api.github.com"
STATES = {"pending", "success", "failure", "error"}
_REPO = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_SHA = re.compile(r"^[0-9a-f]{40}$")


def build_request(token, repo, sha, state, description, context):
    if state not in STATES:
        raise ValueError("invalid state")
    if not _REPO.match(repo) or not _SHA.match(sha):
        raise ValueError("invalid repo or sha")
    body = {"state": state, "context": context, "description": description[:140]}
    return urllib.request.Request(
        f"{API}/repos/{repo}/statuses/{sha}", data=json.dumps(body).encode(), method="POST",
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                 "X-GitHub-Api-Version": "2022-11-28", "Content-Type": "application/json",
                 "User-Agent": "vacua-hosted-gate"})


def set_status(token, repo, sha, state, description, context, retries=3):
    req = build_request(token, repo, sha, state, description, context)
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status
        except (urllib.error.URLError, TimeoutError):
            if attempt == retries - 1:
                raise
            time.sleep(2 ** attempt)
