# Apollyon offline observer: first operational slice

Proposed value: continue collecting useful CI/release observations while Vacua is offline, without granting repair or deployment authority.

This is a deterministic GitHub Actions worker named Apollyon, not a continuously thinking chat session or an LLM agent. It runs fixed, reviewed code and never installs new capabilities by itself.

## Cadence and scope
Schedule: minute 23 every six hours UTC (00:23,06:23,12:23,18:23 nominal); also manual dispatch. Schedules run only after the workflow exists on default branch main and Actions is enabled. GitHub may delay or drop schedule events. PR-only installation does not activate it. No activation variable is needed for this read-only observer; separately reviewed merge activates schedule eligibility. This does not enable the incident poller or change CI_POLLING_ENABLED.

Collect up to 100 open PR records, 100 recent main workflow runs, and PR19 head/check/review metadata. Six GET calls in the normal one-page cycle, 20-second per-call timeout, three-minute job limit, serialized runs. First-page coverage is explicit; not a complete backlog or full readiness score. Duplicate check IDs remain distinct; moving PR head discards its evidence. A failed fetch is UNKNOWN, not healthy. No response error bodies or credentials are printed. A hung/cancelled runner may prevent artifact creation; absence must be detected externally.

Run output: a private observation artifact and Actions run summary, retained three days for artifacts. Run-summary/log retention is controlled separately by repository settings. Missing evidence is not success. It does not send Slack, email or webhooks; create issues/PR comments; rerun failed jobs; edit source/canon; change secrets/settings; merge; or deploy. It does not access GHES or replace the separate live-GHES adapter. No GHES host or token was provided. All previous downloadable packages remain separate deliverables until explicitly staged.

## Tests
python3 -m unittest discover -s ops/ci-response/tests -p test_apollyon_observer.py -v
python3 ops/ci-response/apollyon_observer.py --output apollyon-output

Local live collection needs approved gh authentication; hosted workflow uses the read-only GITHUB_TOKEN for this repository. Do not give it admin/write credentials. Do not execute unreviewed PR branch code or external artifacts. Initial tests use mocked reads only. Hosted/authenticated operation is not claimed until a real successful main run is recorded.

## Cost and activation gates
At four scheduled runs/day and a three-minute limit, scheduled job runtime is capped at twelve job-minutes/day before manual runs/retries and billing rounding. This is NOT a monetary cap or zero-cost promise: Actions compute and storage can incur charges depending on the actual plan, quota, budget and settings. Before merge, verify available included usage and configure a spending stop consistent with Vacua's budget; do not upgrade a plan or deploy Render resources implicitly. A future hourly cadence requires a reviewed schedule change and budget check.

Activation: current-SHA tests/security review, correct main branch and Actions availability, budget acceptance, explicit merge authorization, then manual and scheduled successful runs with artifacts. Observe failures as well as successes. This workflow will not request human approval every six hours. No settings/credentials/billing changes are included in its source commit.

Stop: disable Apollyon read-only observer in Actions and cancel already-running jobs if needed. Disabling does not cancel runs automatically. No rollback of observations is needed. The incident polling switch and its stop procedure are separate.

## Next small capabilities, not installed here
1. Independent missing-heartbeat detector on a separate scheduler. Same-scheduler self-checks cannot prove its own scheduler stayed alive.
2. Daily summary of changes from retained evidence, with approved delivery destination and deduplication.
3. Approved issue-only task queue for classified blockers, with exact-write authorization and no automatic fixes.
4. Read-only health checks for an explicitly allowlisted bridge URL, after source/host resolution and response redaction.
5. A durable queue/worker plus budget-limited model access if true autonomous reasoning is later authorized; no model credentials or inference spending is configured now.

Official references:
https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows
https://docs.github.com/en/actions/how-tos/manage-workflow-runs/disable-and-enable-workflows
https://docs.github.com/en/billing/concepts/product-billing/github-actions
