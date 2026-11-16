# CI response and Apollyon operations runbook

Proposed value: bind incident writes to one approved inbox and preserve explicit stop, recovery and evidence boundaries.

## Status
Review-required correction, not activation or production certification. destination-policy.json ships disabled with null owner/repository IDs and inbox. Existing main-only workflow, polling-runtime, CI_POLLING_ENABLED, least-privilege permissions, trusted checkout, concurrency and job timeout remain required. No settings, merge or live delivery is changed by this file.

## Runbook and hookbook
poll.py selects installed watched workflows, same-repository main failures and push/manual/schedule events. PR-only failures and older-created runs outside the 24-hour window are not covered; schedules have no timing SLA. report.py now writes only comments on one selected open non-PR issue, after validating numeric owner/repository identity, source attempt/SHA and target identity. There is no issue creation, assignment, label, Slack or webhook delivery. Legacy optional-channel configuration blocks execution rather than silently dropping a recipient. See POLLING.md.

Requests are bound internally to policy/payload/endpoint/method/executing SHA. This digest is not a signature or independent human approval. The fixed GitHub client rejects redirects, non-public resolution and arbitrary routes/methods; it pins the selected public IP while verifying TLS for api.github.com, with bounded calls/responses.

## Playbook
Before the business comment, a minimal same-inbox intent comment is written and read back. Receipts must match body, issue URL, bot and positive ID. Exact existing results reconcile as VERIFIED without resending. Intent without verified result means UNKNOWN: hold the batch and reconcile manually. Timeouts, changed sources/policy or mismatched receipts must not trigger blind retries. Never delete intents merely to force another send.

## Stopbook and haltbook
Set repository CI_POLLING_ENABLED=false for subsequent admission; inspect inherited values and already running/waiting jobs separately. With applicable authority, disable the workflow and cancel safe-to-cancel jobs for emergency containment. Cancellation is not rollback. Preserve uncertain outcomes. Resume only after review, budget acceptance and bounded smoke testing. The incident switch does not stop independent observer/world schedules.

## Runtime book
Require one authorized writer and the existing non-cancelling concurrency group. Issue comments provide no global lock, distributed transaction or exactly-once guarantee. Trusted reviewed code/host, GitHub service, TLS trust, platform settings and privileged comment-retention/access controls remain assumptions. This is not a general privileged agent or cross-chain executor.

Observer remains read-only six-hour bounded metadata; OPEN writing remains a daily fixed template/continuity check and fresh sandbox tick, not persistent story progression or canon. Revert creates only a reviewable exact-tip patch, not a production/database/bridge reversal. Retry permits one explicit transient-code retry; empty allowlist disables it. Never use it for ambiguous mutations.

## Store book
Explicit supporting sinks: same-inbox intent comments, fixed workspace response-output and the workflow's fourteen-day response artifact. Local receipts contain digests/state/IDs, not credentials or raw logs. Directory symlinks/traversal are rejected and files atomically replaced through a directory descriptor. Runner loss can lose local evidence; GitHub intents are the durable recovery signal. Neither artifacts nor intents are immutable encrypted WORM storage.

## Validation and handoff
Run the full actual-module test discovery, compilation and current-head CI/security review. Local mocked tests do not prove live provider behavior, settings or hosted scheduling. See POLLING-ACTIVATION.md. The disabled-default test deliberately requires an activation-specific reviewed policy/test change.

destination-impact.json maps this rewrite across the requested book categories and records pending cross-library review. RELEASE-CHECKLIST.md, RELEASE-MONITOR.md and APOLLYON-OBSERVER.md are not newly certified; old optional-channel/replay guidance cannot authorize this executor. Canon and governance authority are unchanged.
