# Ecosystem registry and lint

This folder is the machine-readable map of what each workflow may read, write and call, plus a self-check that keeps the map honest.

## What runs
`ecosystem-lint.yml` runs `lint_workflows.py` on every PR and push to main that touches workflows or this folder. It reports, per workflow: missing registry entry, missing concurrency guard, jobs without a timeout, actions not pinned to a full commit SHA, missing top-level permissions, and `pull_request_target` triggers. Reusable workflows are exempt from the concurrency check because a group inside a called workflow can collide with its caller's group.

## Report mode, then enforce mode
The registry starts in `report` mode, so the lint never fails a run. The final job's name carries the result (for example `ecosystem lint - NO_CONCURRENCY:7;WORKFLOWS:33`), which makes the state readable from the check list without opening logs. Once the counts reach zero, set `"mode": "enforce"` and any regression fails the run.

## What is retained when something breaks
Every run writes a Markdown job summary (first 100 findings) and uploads `ecosystem-report.json` with all findings as an artifact kept for 14 days. A lint step that crashes still leaves its job summary and artifact because the summary and upload steps run with `if: always()`.

## Authority tiers
- `self-serve`: read-only checks and diagnostics, no approval needed.
- `auto-fix-review`: may open a pull request; a human merges.
- `owner-only`: canon, releases, spending, secrets, deploys, merges, branch protection.

A registry entry is a statement of intent, not a permission grant. GitHub token permissions in each workflow still decide what it can actually do.
