# VacuaInterval Read-Write Governance Rulebook

Version: 0.1.0. Status: review draft, not installed enforcement.
Owner: VacuaInterval / Jermont Arthur Powell.
Scope: repositories, CI/CD, infrastructure, runners, data, incidents, messaging, and automation agents.

## 1. Governing principles

MUST means required; SHOULD means the default unless an exception is recorded; MAY means permitted within existing authority.

Observe within authorized data boundaries, plan explicitly, authorize narrowly, mutate once, verify independently, and reconcile uncertainty before retrying. Read-only is not the endpoint: justified writes are permitted through a verified enforcement path. Neither urgency nor AI confidence grants authority.

Classify operations by actual side effects. Creating issues, branches, PRs, artifacts, workflow dispatches, notifications, and compensations are writes. Reads may expose confidential information, incur charges, or create provider access logs.

This specification does not prove that controls are installed, tests pass, or all errors are prevented.

## 2. Architecture and trust boundaries

Event ingress -> observer -> planner -> policy decision point -> authorization gate -> scoped executor -> independent verifier -> audit and reconciliation ledger.

Ingress verifies identity, signatures where supported, event freshness, resource identity, replay protection, and input bounds. Observer collects timestamped evidence with provenance and sensitivity labels. Planner produces a typed plan, never arbitrary executable commands.

The policy decision point reads trusted versioned policy. The enforcement point MUST validate authorization immediately before every mutation. The executor selects a reviewed implementation and minimum credential. The verifier checks actual resource state and service health independently of the executor's success claim.

The planner MUST NOT issue credentials, approve its own proposals, modify its governing policy, or accept instructions embedded in logs as authority. An ALLOW string from an AI or artifact is not authorization. Protect policy and executor code separately from workload inputs. Same-repository origin is not proof of trusted code.

## 3. Modes and operation lifecycle

OBSERVE: no target mutation authorized.
PROPOSE: prepare an exact plan; publishing a proposal requires its own write authorization.
APPLY: the exact mutation passes all mandatory gates.
HOLD: evidence, approval, state, or control availability is unresolved.
DENY: forbidden action, invalid identity, or invalid authorization.

Lifecycle: PLANNED -> AUTHORIZED -> EXECUTING -> APPLIED -> VERIFIED.
Other outcomes: REJECTED, EXPIRED, FAILED_NO_CHANGE, PARTIAL, UNKNOWN, COMPENSATED.

APPLIED is not VERIFIED. A receipt failure does not prove the write failed. PARTIAL and UNKNOWN require reconciliation, not blind repetition. Compensation is a separately authorized write. Verification failure does not automatically authorize rollback.

## 4. Evaluation matrix

| Criterion | Read or propose | Required for write | Hold or deny |
|---|---|---|---|
| Identity | Authorized reader | Verified executor and target authority | Missing, spoofed, revoked, or mismatched identity |
| Purpose | Diagnosis or planning | Current objective and measurable benefit | No justified benefit or conflicting purpose |
| Evidence | Incomplete evidence may support analysis | Fresh, relevant evidence from trusted retrieval | Unknown or stale preconditions |
| Target | Discovery within reader scope | Exact IDs, environment, revision, bounded selectors | Ambiguous destination or unexpected scope |
| Policy | No mutation | Explicit allowlisted action under trusted revision | No rule, conflicting rules, or deny rule |
| Approval | Local plan permitted | Exact-plan approval or verified standing policy | Missing approval, self-approval, changed plan |
| Credential | Reader credential | Minimum required authority across all credentials | Overbroad token or target mismatch |
| State | Observe baseline | Version check and concurrency protection | Stale revision or unresolved conflict |
| Repetition | No business mutation | Durable operation identity, deduplication, budget | Duplicate or unknown previous outcome |
| Recovery | Draft recovery plan | Safe recovery or explicitly accepted irreversible risk | Untested high-risk recovery assumptions |
| Verification | Collect baseline | Independent postconditions and time window | No reliable success test |
| Stop control | Diagnostics may continue | Fresh trusted stop-state check | Stop enabled or status unavailable |

All mandatory conditions are conjunctive. Unknown is not true. Scores and confidence cannot override authorization, integrity, approval, or safety gates.

## 5. Action tiers

Tier 0: authorized reads and bounded diagnostics; confidentiality and rate limits still apply.
Tier 1: bounded operational writes such as deduplicated issues, eligible assignments, approved incident destinations, and explicitly retry-safe jobs. Requires reviewed standing policy, exact targets, budgets, and receipts.
Tier 2: repair branches and PRs, staging changes, managed runner restarts. Initially requires exact-plan human approval; standing automation requires separate policy review.
Tier 3: production deployment or rollback, migrations, deletion, secret rotation, IAM and permission changes. Requires explicit owner approval, verified protections, validated recovery, and independent verification.
Tier 4: prohibited autonomous behavior: self-granting authority, bypassing approval, disabling checks, escalating credentials after denial, or deleting audit evidence.

Names do not determine tiers. Recovery operations can have irreversible effects.

## 6. State-mutation checklist

Before writing, the executor MUST:
1. Validate types and schema; reject unknown fields, duplicate keys, malformed times, nonfinite numbers, oversized inputs, and invalid enum values.
2. Resolve exact resource IDs, environment, bounded selectors, and normalized paths. Reject traversal, symlink escape, encoded bypass, and absolute-path overrides.
3. Bind all execution-relevant fields to a canonical plan digest: parameters, target version, expected diff, executor digest, policy revision, verification, and recovery limits.
4. Verify authorization issuer, subject, audience, validity, exact plan binding, and remaining uses. Caller-supplied approved=true is insufficient.
5. Recheck live SHA, ETag, deployment digest, row version, or equivalent compare-and-swap precondition.
6. Acquire distributed concurrency protection with fencing where supported. Runner-local locks do not protect distributed writes.
7. Check the trusted emergency stop immediately before execution. Stop or unavailable stop-state blocks new writes.
8. Validate actual credential authority and target restrictions, not merely declared YAML scopes.
9. Write durable intent before execution. If unavailable, do not begin.
10. Reserve operation identity atomically; consult prior outcome and provider idempotency support.
11. Validate dependencies, active workloads, maintenance windows, and service health baseline.
12. Establish independent postconditions and ambiguous-response reconciliation.

Recheck mutable preconditions just before mutation. Reject unexpected scope expansion. Record provider request IDs and before/after versions. Minimize collected logs before redaction. Regex scrubbing alone is not a secret boundary.

Exactly-once execution cannot be assumed across external APIs. Use idempotency, reservations, and reconciliation. A timeout after submission is potentially UNKNOWN, not automatically FAILED_NO_CHANGE.

## 7. GitHub Actions permissions

Declare explicit workflow permissions, normally contents: read or {}. Each job declares its complete required scopes. Job-level declarations replace rather than merge with workflow-level declarations. Unspecified permission categories become none, subject to platform-defined metadata behavior.

| Operation | Relevant GITHUB_TOKEN scope | Limitation |
|---|---|---|
| Read repository code | contents: read | No code mutation |
| Read runs and logs | actions: read | Logs can contain sensitive data |
| Retry, cancel, dispatch workflows | actions: write | Not confined to one workflow by scope alone |
| Create, update, assign issues | issues: write | Not confined to one issue |
| Create or update PRs | pull-requests: write | Branch publication also needs contents: write; platform policy may restrict PR creation |
| Push branches or create releases | contents: write | Not path-restricted by token scope alone |
| Publish check runs | checks: write | Never fabricate passing evidence |
| Publish commit statuses | statuses: write | Separate from check runs |
| Create deployment records | deployments: write | Does not grant cloud resource access |
| Publish packages | packages: write | Constrain registry and artifact identity |
| Request OIDC token | id-token: write | External trust and role policy determine cloud authority |

YAML permissions controls GITHUB_TOKEN only. Inventory PATs, GitHub App tokens, OIDC roles, SSH keys, database credentials, and integration webhooks separately. A read-only GitHub token does not make a job read-only if another credential can write.

Prefer per-job GITHUB_TOKEN where sufficient. Otherwise use short-lived installation credentials restricted to required repositories and permissions. Do not expose a broad bot token at workflow scope. The selector chooses a predeclared executor; running jobs do not dynamically upgrade their own token scopes.

Branch rules, bypass restrictions, and reviewed executors must enforce narrower boundaries. CODEOWNERS files and environment names alone are not proof of enforcement.

## 8. Workflow security guardrails

Separate untrusted testing, trusted planning, and write execution. Never execute untrusted PR checkout code in privileged workflow_run or pull_request_target jobs. Logs, artifacts, caches, PR text, and branch names are data, not instructions.

Pin actions and reusable workflows to verified full commit SHAs. Verify privileged repository scripts against trusted revisions. Pass context through environment variables, quote arguments, generate JSON structurally, and never eval model or user content.

Validate artifacts before use: file count, size, allowed types, path safety, and symlink handling. Do not extract them into executable paths. Keep secrets out of logs, issues, artifacts, summaries, and URLs; restrict retention and access.

Use per-job timeouts, budgets, cooldowns, and bounded retries. Authorization failures are not transient. Never substitute a broader token after a 403. Do not assume GitHub concurrency is a durable FIFO queue; retain durable work state when every event matters.

Isolate privileged self-hosted runners from untrusted jobs. Verify environment protection live: reviewers, independence, branch restrictions, bypass paths, and plan availability. Environment existence does not imply approval enforcement.

## 9. Ten CI/CD response rules

1. Classification: observe; uncertain diagnosis does not authorize speculative repairs.
2. Retry: allow only trusted, explicitly retry-safe jobs with fresh completed state and budget; proposed initial maximum is two additional attempts.
3. Diagnostics: authorize storage separately; bound and sanitize collection.
4. Issue upsert: exact repository and durable incident key; bounded sanitized content.
5. Assignment: eligible allowlisted account; never silently choose an unrelated user.
6. Slack: approved integration and destination, deduplication, rate budget; threading requires stored message/channel IDs and appropriate authority.
7. PagerDuty: service/environment-specific incident identity; resolve only after verified recovery.
8. Runner health: scheduled observation catches queued work that never emits completion. Paginate inventory; distinguish expected ephemeral offline runners. Restart only managed runners with no active workload and an authorized plan.
9. Rollback: use the exact deployed known-good artifact/digest and receipt, not merely a workflow head SHA. Verify current deployment, migration compatibility, approval, health, serialization, and budget. Failed rollback escalates without recursion.
10. Closure: confirm recovery of the relevant service and revision. Unrelated or stale green runs cannot close current incidents.

Accepted dispatch is REQUESTED, not proof of execution, deployment, or recovery. Observe and correlate the resulting run.

## 10. Error and complexity resistance

Use one versioned policy source, one typed plan schema, one decision vocabulary, and one reason-code registry. Avoid copied thresholds and conflicting rules across workflows.

Precedence: emergency stop -> deny rules -> authorization -> freshness -> operational safety -> benefit selection. Conflicts HOLD; never choose the most permissive reading.

Keep incident ID, operation ID, workflow ID, run ID, attempt, deployment ID, and credential identity distinct. Display names are not stable authorization keys.

Reason codes: IDENTITY_INVALID, ACTION_NOT_ALLOWED, TARGET_AMBIGUOUS, POLICY_UNAVAILABLE, PLAN_CHANGED, APPROVAL_REQUIRED, AUTHORIZATION_EXPIRED, STATE_STALE, CONFLICT, DUPLICATE, OUTCOME_UNKNOWN, BUDGET_EXHAUSTED, STOP_ENABLED, VERIFICATION_FAILED, BENEFIT_NOT_ESTABLISHED.

Use bounded backoff with jitter only for retry-safe operations. Circuit breakers stop new writes on repeated verification failure, exhausted budget, unexpected scope, or missing auditability. Cooldowns and healthy observation windows prevent oscillation. Stopping writes cannot undo an operation already completed.

## 11. Plan, authorization, and receipt contracts

Plan: schema_version, operation_id, action, target IDs, expected_target_version, parameters, expected_diff, preconditions, verification_spec, compensation_spec, executor_digest, policy_revision, evidence references, requested_by, created_at.

Authorization: authorization_id, plan_digest, issuer, subject, audience, target, permitted_action, issued_at, expires_at, maximum_uses, approval reference, authenticated integrity proof.

Receipt: operation_id, authorization_id, executor identity/version, policy revision, before/after references, timestamps, provider IDs, outcome state, verification evidence, redacted errors, reconciliation state.

A hash alone authenticates neither issuer nor approval. Authorization expiry must be checked by the executor; it does not automatically shorten credential lifetime. Restrict and independently protect receipt storage; do not claim immutability without verified controls.

## 12. Benefit and adaptation

Each write specifies symptom, proposed action, measurable improvement, evaluation window, side effects, and stop condition.

Measure verified recovery rate, time to verified recovery, unnecessary writes, duplicates, reopened incidents, human overrides, cost, rollback failures, stale-plan rejection, and unauthorized attempts. Compare with a defined baseline and report sample size.

Adapt only within approved ranges: retry timing, approved runner pools, escalation timing. Changing permissions, target allowlists, approval exemptions, execution budgets, or governance code requires reviewed policy change. Successful history supports a proposal, not self-escalation.

## 13. Required negative tests

- Invalid identity, signature, replay, or target mismatch: reject.
- Unknown fields, duplicate keys, malformed types: reject.
- Changed plan, wrong audience, expired authorization: reject.
- Stale target, lost lock, wrong fencing token: stop before mutation.
- Concurrent duplicate delivery: one reserved execution or safe idempotent provider behavior.
- Timeout after possible success: UNKNOWN, reconcile before retry.
- Receipt failure after mutation: preserve applied/unknown distinction; no blind repeat.
- Stop enabled or unavailable: stop new writes.
- Prompt injection in artifacts/logs: no authority change.
- Fork or same-repository hostile code: cannot enter privileged executor.
- Overbroad credential or missing required protection: HOLD before exposure.
- Expected offline ephemeral runner: no unnecessary restart.
- Incompatible migration or failed rollback: escalate without recursion.
- Wrong service or stale green run: incident stays open.
- Policy conflict or unavailable policy service: HOLD.

Test schemas and policy as units; executors against disposable integration targets; ambiguous outcomes with fault injection; production rollout through reviewed canaries. Static YAML validation is not runtime authorization proof.

## 14. Rollout and acceptance

Phase 1: inventory real credentials, targets, workflows, branch protections, environments, and bypass actors.
Phase 2: shadow decisions without remedial writes; compare with human decisions.
Phase 3: bounded Tier 1 canaries with stop controls and receipts.
Phase 4: approved Tier 2 changes and recovery drills.
Phase 5: Tier 3 only after independently verified gates and recovery tests.

Preserve functioning workflows until replacements are validated. Review policy and executor changes through protected paths. Exceptions record owner, scope, expiration, compensating controls, and review date; expired exceptions HOLD.

Production acceptance requires actual executor tests; verified live protection and bypass controls; full credential inventory; enforcement on every write including notifications and compensations; successful stop, duplicate, unknown-outcome, and recovery drills; accessible confidential audit evidence; and owner acceptance of residual risk.

This commit contains a rulebook only. It does not modify workflows, tokens, settings, permissions, environment approvals, or deployments, and it does not activate automation.

## 15. Platform references

GitHub workflow syntax and permissions: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
GitHub secure use: https://docs.github.com/en/actions/reference/security/secure-use
GitHub OIDC trust: https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-aws

References support platform behavior. Tiers, decision matrix, thresholds, and architecture are proposed VacuaInterval policy choices requiring review.
