# Polling activation master checklist

Proposed value: an evidence-bound path from passing checks to verified scheduled operation.

This checklist supersedes old activation assumptions, not repository policy. All items below must be revalidated at the actual release SHA. A prior green commit does not certify this new monitor commit. Owner roles are proposed assignments, not accepted human approvals.

## A. Current-SHA checks (CI maintainer)
- [ ] Coordinated evidence gate
- [ ] Workflow-security evidence and diagnosis
- [ ] Storyflow evidence and diagnosis
- [ ] Review-freshness evidence and diagnosis
- [ ] Validator property tests
- [ ] CI response package validation, including retry, polling-selection and monitor unit tests
- [ ] All other effective required checks, with exact contexts and source apps recorded
- [ ] Individual jobs named test outside this package mapped before any further renaming
- [ ] Full poller integration drills: API outage, pagination, no workflows, no candidates, partial sends, ambiguous API outcomes, rerun race and delivery marker placement

## B. Branch and review gates (maintainer / repository admin)
- [ ] PR description updated to polling design and actual head
- [ ] Current code/security review recorded; no unresolved blocking threads
- [ ] Draft removed after review readiness confirmed
- [ ] Effective main protection and inherited rules inspected
- [ ] PR-only entry, required checks and review policy enforced
- [ ] Stale-approval handling and code-owner review configured as applicable
- [ ] Force-push/deletion and bypass restrictions documented
- [ ] Unique required job names verified; update any dependent branch rule before enforcing renamed check
- [ ] Explicit exact-revision merge authorization from Vacua

## C. Coverage and configuration (CI maintainer / security reviewer)
- [ ] Actual retry-safe caller and documented transient codes; empty allowlist until justified
- [ ] Actual top-level scanner mapped; example paths are not installed coverage
- [ ] Watched main workflow inventory approved; PR-only failures remain outside current poller scope
- [ ] 24-hour creation-window blind spot accepted explicitly or fixed with reconciliation state
- [ ] Selected delivery channels recorded: GitHub-only, Slack and/or signed webhook
- [ ] Selected secret/variable names configured and verified without revealing values
- [ ] Assignable incident owner configured or optional assignment explicitly waived
- [ ] Retention/redaction, at-least-once notification limits and late-channel replay policy reviewed

## D. Environment and deployment gates (release owner / operations)
- [ ] Decide whether to bind the poller to a dedicated runtime environment
- [ ] If used: create environment, restrict to main, bind job, and scope selected secrets
- [ ] Do not require a reviewer for every unattended scheduled poll; use separate one-time activation approval
- [ ] Do not require a post-merge main-only poll as a pre-merge status check (circular dependency)
- [ ] Production mutation stays outside this monitor; separate protected deployment workflow if needed
- [ ] Any production deploy and recovery share non-cancelling serialization and durable lease as appropriate

## E. Activation acceptance (CI maintainer / release owner)
- [ ] Reviewed merge recorded with merge SHA
- [ ] Polling workflow contents present and enabled on default branch
- [ ] First manual main polling run successful with diagnostic artifact
- [ ] Controlled same-repo/main failure creates incident and selected notification receipts
- [ ] Next poll suppresses repeat delivery for the same run/attempt
- [ ] Subsequent event=schedule run succeeds
- [ ] No-candidate success distinguished from actual failure-delivery proof
- [ ] Independent dead-man monitor installed; stop/recovery procedure tested
- [ ] Operator accepts handoff and Vacua authorizes active-and-validated declaration

## Evidence format
For each item record status (PASS/PENDING/BLOCKED/UNKNOWN/WAIVED), responsible person, commit/run/attempt, evidence link, UTC observation time, reviewer and waiver reason. Missing evidence is not PASS. Never store token values. This is a planning checklist, not an approval record or an enforced GitHub rule.
