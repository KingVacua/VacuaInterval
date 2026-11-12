# Trusted-main polling correction

Proposed value: preserve incident reporting without the prohibited privileged completion trigger.

This document supersedes workflow_run activation instructions in RUNBOOK.md. The original report.py is reused unchanged through a locally generated metadata envelope populated by authoritative GitHub API responses. No failed-branch code, artifacts or logs are downloaded.

ci-response-events.yml now supports schedule and workflow_dispatch only, with a main-only job guard and a fixed non-cancelling concurrency group. It checks out trusted github.sha. The poller watches explicit workflow paths, same-repository main-branch failures, and push/manual/schedule source events only. PR-only failures are not notified by this main-only policy; their native checks remain visible. Example project workflow paths must still be mapped to installed standalone workflows.

Every nominal fifteen minutes, or on manual dispatch from main, the poller examines runs created in the preceding 24 hours and whose metadata was updated in that window. Long-running or old rerun incidents outside the creation window are not covered. API listing failures fail visibly. This is a bounded incident poller, not complete archival reconciliation. GitHub scheduling can be delayed.

After reporter completion and an authoritative attempt recheck, a bot-owned issue comment records the run-and-attempt delivery marker. Subsequent polls skip marked deliveries. A partial delivery failure does not create a marker and is retried at the next poll. A crash after external delivery but before marking can cause duplicate messages; webhook receivers must deduplicate. Configuration absent on first successful report is considered disabled, not pending; adding a channel later does not replay already marked incidents.

Source diagnostic artifacts and incident issue logic remain unchanged. Per-run responder metadata is archived beneath response-output. Secrets, actual scanner mapping, caller setup and required repository reviews remain prerequisites. Nothing changes security policy, resets branches, merges this PR, or configures live credentials.

Validation: package CI now discovers test_poll.py alongside retry tests. Check GitHub results after committing; no successful CI result is claimed by preparing this patch. Scheduled reporting activates only after reviewed merge to main.
