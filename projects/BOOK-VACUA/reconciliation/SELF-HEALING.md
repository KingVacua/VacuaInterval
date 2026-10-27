# Bounded self-healing and outcome restoration

Scope: BOOK-VACUA approved-repair execution only. Does not modify Brain/Bible during installation or extend existing write permissions. No autonomous source-code rewriting or rollback.

Implemented slice: retry transient GET failures at most three attempts with bounded backoff/jitter; never retry writes automatically; do not retry HTTP authentication/permission errors; do not retry certificate-verification failures. Persist local checkpoints before writes and before ref publication. If the core executor reports failure, inspect the intended commit's reachability, ancestry/tree and exact approved file hashes. Restore a verified execution receipt if the approved commit was actually published despite an uncertain response. No new write is performed by recovery.

Not-applied, conflicting and unverified outcomes stay distinct. A newer main is not assumed to have identical contents even if it contains the saved commit. Stale plans still require rebuilding and renewed approval. All owner, scope, digest, revision and structural gates in approved_repair.py remain active.

Six isolated wrapper tests passed against a test API stand-in. CI imports the actual installed core; complete live integration/publication is not yet verified. The workflow archives checkpoint and report JSON files. Logs contain metadata/hashes, not tokens or full plans.

Limits: checkpoints are local to the runner; artifact upload is best-effort. Hard runner loss before upload is not automatically restored. This is same-process interrupted-call recovery, not a durable cross-run recovery service. No deployed watchdog, hosted worker restart, database repair, source-code baseline vault or automatic rollback is installed. The core may print a provisional failure before the wrapper emits the final recovery result. Neither checkpoint files nor artifacts are tamper-proof.

Source-code self-restoration remains approval-gated: identify a reviewed baseline, compare against current code, prepare a narrow inverse/replacement plan, test in isolation, obtain exact authorization and verify the saved revision. Never reset main, erase later work, disable tests or broaden credentials to recover. Existing repair allowlist does not include code files; code restoration requires a separately approved connector write or reviewed extension, not this workflow.

