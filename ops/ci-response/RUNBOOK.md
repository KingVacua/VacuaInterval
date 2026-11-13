# CI response and Apollyon operations runbook

Proposed value: operate bounded CI response and offline work from one accurate procedure, with explicit activation, stop, storage and cross-book dependencies.

## Scope and current authority
This is the branch-staged runbook for the CI response package, read-only observer and OPEN world-writing batch. Source code on a branch is not a hosted execution receipt. It is not production certification or proof that environments, secrets, branch rules or budgets are configured.

This edition integrates and supersedes the earlier workflow_run instructions in this file. Incident reporting uses scheduled polling plus manual dispatch. Do not re-enable workflow_run or weaken repository security policy to make an old instruction work. Existing approval-gated repairs remain separate and authoritative within their actual scope.

## Operational library and reconciliation contract
Every accepted operational change must assess all relevant book categories, regardless of filenames:
- Runbooks: executable procedures, prerequisites, verification and operator handoff.
- Playbooks: diagnostic choices, incident scenarios, escalation and recovery decisions.
- Hookbooks: schedules, events, API/webhook contracts, signatures, deduplication and integration boundaries.
- Stopbooks: admission stop, draining, checkpointing and safe shutdown.
- Haltbooks: emergency suspension, active-work handling, escalation and authorized resumption.
- Runtime books: execution identity, approved versions, timeouts, concurrency, quotas, budgets and health requirements.
- Store books: persistence, schemas, retention, access, recovery, reconciliation and deletion policy.
- Governance, security, canon, dependency and other registered books: authority and cross-system constraints.

These are project review categories, not a claim that a separate file exists for each. Inventory exact paths, refs, owners and revisions. An unmapped category is UNKNOWN, not silently absent or complete. No new authority is created by a book name.

For every affected category record UPDATE_REQUIRED, VERIFIED_NO_CHANGE, BLOCKED or NOT_APPLICABLE with evidence and rationale. Prefer one coherent update to existing authoritative material over a duplicate master document. Preserve historical versions and unresolved conflicts. A documentation edit does not apply runtime configuration.

Programming handoffs must bind source/target revisions, changed behavior, affected books, tests, approvals, budget impact, safe stop and recovery. Changed revisions invalidate stale evidence. UNKNOWN/BLOCKED safety, runtime or storage dependencies prevent activation until resolved or explicitly handled under applicable authority. This contract is documentation, not an installed automated validator.

## Components and limits
1. Retry: retry.sh permits one in-job retry only for explicitly justified transient exit codes. Empty allowlist disables retries. Do not automatically rerun privileged jobs, hide flaky tests or exclude tests.
2. Incident reporter: ci-response-events.yml schedules trusted-main polling and supports manual dispatch. It selects eligible same-repository main failures through poll.py. PR-only failures are outside current coverage. Searches based on runs created within the last 24 hours can miss older-created runs that fail later.
3. Reporting boundary: report job requires this repository, refs/heads/main and CI_POLLING_ENABLED=true in the pre-job variable context; it references polling-runtime. Missing/false skips reporting, not an operational pass. Inspect organization-inherited variables and use an explicit repository false value during setup. Do not put the activation switch only at environment scope.
4. Notifications: GitHub issues with optional Slack and signed HTTPS webhook. No raw logs or source-process exit codes are inferred from workflow metadata. Incident issue/delivery deduplication is not an exactly-once guarantee; ambiguous API outcomes and partial delivery require reconciliation before replay.
5. Revert proposal: manual operation creates a reviewable patch only for an eligible exact main tip. It cannot reset/push/merge or roll back production, databases or settled bridge transfers.
6. Read-only observer: apollyon-observer.yml collects bounded metadata every six hours and emits artifacts/summaries. First-page limits are explicit; it does not certify complete history or authorize release.
7. OPEN writing batch: apollyon-world-work.yml runs daily, emits a fixed draft template and continuity review, and exercises a fresh sandbox for one tick. It is not fresh LLM generation, persistent world progression or a story occurrence.

## Preconditions before merge and activation
- Review the current revision and applicable security/CI checks; obtain eligible human review and explicit exact-merge authorization. CODEOWNERS and freshness CI alone are not proof of enforced human approval.
- Verify effective main rules, exact required contexts/source apps, bypass restrictions and unresolved review requirements through authoritative settings. Unknown access is not a passing rule.
- Accept actual Actions compute/storage usage and quota/budget. Observer/world schedules become eligible on the default branch without the incident switch. Do not merge them assuming that CI_POLLING_ENABLED controls all automation.
- Keep the incident switch explicitly false until incident environment, workflow coverage and selected delivery configuration are verified.
- Pre-create polling-runtime and inspect exact main-only deployment refs, tag exclusions, plan entitlement and unattended-compatible protections. Runtime recurring review/timer gates can prevent unattended operation; separate one-time activation approval from recurring polling. Environment creation alone does not enforce a job that fails to reference it.
- Map actual watched top-level workflows/scanner through the current polling implementation. Examples are not installed coverage. Review the 24-hour selection limitation and delivery failure/replay behavior.

## Local and CI validation
Run:

python3 -m unittest discover -s ops/ci-response/tests -v
python3 -m py_compile ops/ci-response/report.py ops/ci-response/poll.py ops/ci-response/release_monitor.py ops/ci-response/apollyon_observer.py ops/ci-response/apollyon_world_work.py
bash -n ops/ci-response/retry.sh

Run repository workflow-security checks and YAML/action validation as configured. Check that world-kernel validation actually runs before accepting hosted writing behavior. Local fake-engine tests do not prove real kernel execution or scheduling. Any new commit requires current-head CI/review reassessment; earlier green records remain historical evidence.

## Channel and integration setup
Choose GitHub-only reporting or explicitly selected external channels. Configure only selected credentials through secure settings, never chat/issues/logs:
- Slack: CI_SLACK_BOT_TOKEN secret and CI_SLACK_CHANNEL variable; grant the bot appropriate channel access and chat:write.
- Webhook: CI_INCIDENT_WEBHOOK_URL and CI_INCIDENT_WEBHOOK_SECRET secrets.
- Optional assignment: CI_INCIDENT_ASSIGNEE, verified as eligible.

Do not silently waive partial configuration or redirect to an unrelated destination. Review unnecessary repository-level secret copies when scoping credentials to an environment. Optional delivery being absent is distinct from broken selected delivery.

Webhook contract: HTTPS with HMAC-SHA256 over timestamp + '.' + exact JSON bytes. Redirects are refused. Receiver must validate signature in constant time, enforce freshness and deduplicate X-CI-Event-ID. A sender success response does not establish downstream business processing.

## Polling activation and operational acceptance
After reviewed merge, verify actual main workflow code and release identity. Only after environment/channel/coverage/budget evidence and explicit authorization, set repository CI_POLLING_ENABLED=true. This allows subsequent manual AND scheduled eligible runs; it does not itself dispatch a job. The schedule is minute 11,26,41,56 hourly, with no timing SLA.

Verify manual main run, diagnostic artifact, controlled eligible failure, selected incident/notification receipts, repeat suppression and a later schedule event. A no-candidate success does not prove delivery. Correlate run ID, attempt, source SHA and actual deployed artifact where relevant. Postmerge proofs are not circular premerge checks. Record independent heartbeat monitoring and operator acceptance before claiming continuously monitored operation.

## Stopbook: planned pause
Incident reporting: set the explicit repository CI_POLLING_ENABLED=false and inspect inherited values. This prevents future jobs passing the guard; it does not cancel already admitted/running/waiting jobs or undo notifications. Inspect those separately.
Observer/world: disable their specific workflows if a pause is needed. Their schedules do not use the incident switch. Preserve evidence and pending work; do not delete state as a substitute for stopping admission. A source-document change is not a runtime stop.

## Haltbook: emergency containment and resumption
With applicable authority, disable affected workflows and separately cancel active/waiting runs when cancellation is safe. Do not apply CI cancellation to transactional production work. Preserve provider IDs and uncertain outcomes for reconciliation. Never blindly retry a possible successful write or recursively roll back.

Resume only after cause/risk review, current source and configuration checks, confirmed budget/credentials, required approval and bounded smoke testing. Document what remained stopped and what is verified; no automatic authority escalation after denial.

## Runtime book: bounded operation
Keep exact reviewed checkouts and pinned actions, persist-credentials:false, explicit least-privilege jobs, per-job timeouts and appropriate serialization. Incident and revert operations must not inherit cancel-in-progress behavior intended for superseded tests. A serialized Actions group is not a durable task queue.

Read-only GitHub permissions do not prove every credential in a job is read-only. Inventory external integrations separately. Never execute untrusted PR artifacts, logs or user/model commands in a privileged controller. No new paid service/model/plan or self-granted permission is authorized here.

## Store book: evidence and recovery
Preserve per-run/attempt provenance, diagnostic output, hashes and before/after references without secrets or raw sensitive logs. Actual retention is defined by each workflow and repository settings; verify it rather than copying one global retention number. Artifacts are not encrypted external WORM storage or a durable database. Regex masking is not complete DLP.

Hard runner loss/cancellation can prevent upload. Missing artifacts must remain explicit. Keep incident delivery markers and uncertain external outcomes distinct from test success. Review partial-send failure, marker placement, API errors and replay behavior before activation. Source reverts do not restore external state.

## Unimplemented or separately gated
No production rollback, runner recycling, PagerDuty, automatic test exclusion, autonomous canon editing, persistent evolving worlds, privileged settings controller, independent heartbeat service or budget-enforcement ledger is installed by this runbook. The separate downloaded governance/GHES/budget prototypes are not repository installations.

Related procedures: POLLING.md, POLLING-ACTIVATION.md, RELEASE-CHECKLIST.md, RELEASE-MONITOR.md and APOLLYON-OBSERVER.md in this directory. Reconcile those records and actual workflow code before treating this edition as a complete cross-book certification.

This is a review-required documentation correction within PR19's existing scope. It does not enable polling, install a new agent, change repository settings or merge the PR.
