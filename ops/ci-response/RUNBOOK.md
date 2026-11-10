# CI failure response templates

Proposed value: bounded retries and incident evidence without bypassing approved repair gates.

## Scope and status
Branch-staged reference implementation, not production-certified or live-validated. This commit adds four workflows, two supporting scripts, tests and this guide. It supersedes earlier draft snippets only for the files committed here; no claim that all files in the earlier download are installed.

## Ten response actions
1. Retry: retry.sh performs one in-job retry for explicit tool-specific transient exit codes. Empty list disables retries. workflow_run reports the final outcome; it cannot supply process exit codes. No privileged cross-run auto-retry is enabled.
2. Slack: chat.postMessage with bot token, channel ID, JSON ok verification, no raw logs or unfurls.
3. Issue creation: one bot-owned incident issue per failed run under normal execution; optional auto-assignment. Updates body and reopens on later failure. Ambiguous API outcomes can still duplicate issues.
4. Evidence: per-attempt logs, exit codes, provenance and checksums; source artifacts retained seven days, responder metadata fourteen. This is not encrypted external WORM storage. Review logs for secret leakage.
5. Concurrency: superseded package CI runs cancel on the same ref; incident and revert jobs do not cancel in progress. Never apply CI cancellation to production.
6. Flake tagging: recovered retry creates flake-candidate.txt and an annotation. No automatic test exclusion or privileged quarantine label; investigate before approving quarantine.
7. Regression rollback: manual dispatch creates a revert patch only for the current non-merge main tip. No branch reset, push, automatic revert application, deployment rollback or merge. Existing approved repair flow remains authoritative.
8. Security triage: example standalone project-security-scan.yml failures get security-triage, not a fabricated vulnerability severity. Existing book-vacua-security-audit.yml is workflow_call-only; map actual top-level scanner before activating this feature.
9. Lockfile integrity: optional npm ci --ignore-scripts plus unchanged lock hash and clean manifest diff. Pin Node/npm through your approved setup before enabling. Python/Rust support is not included.
10. Webhooks: HTTPS HMAC-SHA256 over timestamp + '.' + exact JSON bytes. Redirects refused. Receiver must check timestamp freshness, constant-time signature comparison and X-CI-Event-ID deduplication.

## Installation
1. Review these additions in the isolated branch. No existing workflow is replaced.
2. Run python3 -m unittest discover -s ops/ci-response/tests -v, python3 -m py_compile ops/ci-response/report.py and bash -n ops/ci-response/retry.sh. Run actionlint and repository policy gates in CI.
3. Set CI_SLACK_BOT_TOKEN secret and CI_SLACK_CHANNEL variable; grant chat:write and invite the bot. Set CI_INCIDENT_ASSIGNEE variable to an assignable collaborator.
4. Optionally set CI_INCIDENT_WEBHOOK_URL and CI_INCIDENT_WEBHOOK_SECRET secrets. Missing both disables webhook delivery; partial Slack configuration fails visibly.
5. Create a caller named Project retry-safe CI using ./.github/workflows/ci-response-reusable.yml with test_script: ci/test.sh. Supply only a reviewed side-effect-free script. transient_exit_codes defaults empty; add codes only after documenting their meaning. npm_lock_check defaults false.
6. Add your actual top-level scanner name to ci-response-events.yml and its exact path to report.py. Do not classify unrelated aggregate-job failures as security vulnerabilities.
7. Review workflow_run against repository policy. Existing acceptance-evidence uses trusted-main polling; do not weaken that protection just to pass this template. The privileged responder checks out trusted event github.sha and never failed-branch artifacts.
8. Enforce CODEOWNERS review for .github/workflows and ops/ci-response plus required existing checks via repository rules. Do not assume CODEOWNERS alone enforces review.
9. Merge only after gates and review. workflow_run completion reporting becomes active only on the default branch. This commit does not configure secrets or repository settings.
10. Drill transient recovery, persistent failure, invalid Slack token, stale event, manifest mismatch and refused stale revert SHA. Confirm archived evidence and issue notifications.

## Revert operation
Dispatch CI regression revert proposal on main with the exact current tip SHA. Review the patch and apply it in a separate branch through the existing approved repair process or a reviewed PR. No automatic destructive branch rollback is permitted. Database and settled bridge transfers are not reversed by source reverts.

## Limits
No runner recycling, production mutation, PagerDuty, stale-lock deletion or scheduled watchdog in this commit. No raw log snippets are published to issues or Slack. Cancelled runs are ignored. Hard runner loss can prevent evidence upload. Incident issues require manual recovery closure. Optional channels record configuration in delivery.json. Slack/webhook sends may repeat after manual rerun; receiver should deduplicate. Source-process logs are untrusted; secret masking is not complete DLP. Security review and live GitHub testing remain required.
