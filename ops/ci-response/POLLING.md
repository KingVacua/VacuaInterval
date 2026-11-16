# Destination-bound trusted-main polling

Proposed value: report eligible failures only at a reviewed inbox, without rerouting or blind replay.

poll.py now calls report.process directly: no workflow_run trigger, temporary event envelope, per-run directory switching, dynamic issue creation or optional delivery fan-out. Disabled/invalid policy fails preflight before polling or output. Source selection remains installed watched paths, completed failure/timed_out, main, same repository, push/manual/schedule; the 24-hour creation/update window is incomplete coverage.

One approved open non-PR issue is the business destination. Numeric owner/repository identity, source attempt/SHA, request digest and receipt identity are checked. Same-inbox intent comments and declared diagnostic storage are explicit supporting sinks. Exact existing result means VERIFIED without repost. Intent without verified result means UNKNOWN and holds the batch. A lost result response may reconcile from the exact existing result; it must not cause a new blind send. Legacy delivery markers are not authorization for this inbox.

This intentionally removes issue-per-failure creation, assignments, labels, Slack/webhooks and automatic replay after partial delivery. Clear legacy channel configuration through authorized settings changes; otherwise preflight blocks. Do not automatically migrate old incidents. Require one authorized writer: workflow concurrency is not a cross-workflow lock or exactly-once guarantee. Run current tests/security review and use POLLING-ACTIVATION.md; preparation is not activation or hosted proof.
