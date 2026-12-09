"""Pure event routing: decide which commit SHA (if any) a delivery asks us to gate."""
PR_ACTIONS = {"opened", "synchronize", "reopened", "ready_for_review"}


def target_for(event: str, payload: dict, repo: str, branches: set[str]) -> str | None:
    repo = repo.lower()
    full = (payload.get("repository") or {}).get("full_name", "")
    if full.lower() != repo:
        return None
    if event == "pull_request":
        if payload.get("action") not in PR_ACTIONS:
            return None
        head = (payload.get("pull_request") or {}).get("head") or {}
        head_repo = (head.get("repo") or {}).get("full_name", "")
        if head_repo.lower() != repo:  # forks never run here
            return None
        return head.get("sha")
    if event == "push":
        ref = payload.get("ref", "")
        after = payload.get("after", "")
        if (ref.startswith("refs/heads/") and ref[len("refs/heads/"):] in branches
                and after and set(after) != {"0"}):
            return after
    return None
