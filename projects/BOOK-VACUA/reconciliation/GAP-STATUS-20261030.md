# Self-healing repair status — 2026-10-30

Baseline inspected: c6d6e64f82d173f3b68a4747fc78a71a07d2c643. This is operational documentation, not Brain/Bible content or canon approval. The pre-existing RECOVERY-PLAN-20261029.md remains unchanged.

## First repair batch
Strict patch field sets, unparsed-text rejection, required section metadata, duplicate/unknown metadata rejection, protected metadata transitions, index membership/status checks, heading preservation, append-only parent ordering and UTF-8 checker reads. Updated synthetic legacy fixtures do not weaken assertions. Added 20 deterministic regression methods and a separate read-only CI gate for the complete stdlib suite; Hypothesis remains separately configured.

Local evidence before installation: original document checker and approved executor were verified against Git blob hashes f0b11800fd8f31b69eb92b5f85cd2ec93d466e17 and 9418257a4aad8edad75ac43e86748c02210494e6. The 9 embedded checker tests, 20 new regression methods and 7 approved-repair tests passed (36 methods). The generated regression includes 100 Unicode and 25 unknown-field examples. Running the new regressions against unmodified checker logic produced 42 failing assertions/subtests and one error; these are not 43 distinct defects. Full Hypothesis execution, 6 existing recovery tests, current real-document baseline validation and hosted CI were not run locally. CI will discover at least 33 stdlib methods plus 9 embedded checks. No actual publication, restart recovery or restoration drill is certified by this batch.

The normal repair path intentionally cannot modify protected section metadata, existing headings/bodies, parents or other sections. Such corrections need a separately reviewed migration; this update creates no override flag. Markdown schema is single-line fields; unsupported multiline content blocks pending explicit migration. Size cap is two million UTF-8 bytes per document. Scheduled/manual self-audit is not historical drift verification.

## Audit queue
PREPARED means drafted/tested where stated; it does not mean installed or accepted in hosted execution. No finding is certified closed by this document.

| ID | State | Next evidence required |
|---|---|---|
| SH-01 | OPEN | Durable journal and fresh-process recovery drill |
| SH-02 | OPEN | Storage-fault fallback and independent receipt sink |
| SH-03 | PREPARED | Install metadata policy; verify real baseline and hosted tests |
| SH-04 | PREPARED | Run new routine repair CI and configure approved required checks |
| SH-05 | OPEN | Real client/core/wrapper fault harness and sandbox publication |
| SH-06 | UNVERIFIED | Rulesets, review and least-privilege enforcement |
| SH-07 | OPEN | Approval expiry/revocation/consumption ledger |
| SH-08 | OPEN | Reviewed baseline vault and source restore executor |
| SH-09 | OPEN | Three-way inverse proposal and concurrent-edit rollback drill |
| SH-10 | OPEN | Rate-limit-header-aware repair retry policy |
| SH-11 | OPEN | Full transport/schema exception taxonomy |
| SH-12 | OPEN | Absolute deadline and circuit budget |
| SH-13 | OPEN | Lost commit-creation response reconciliation |
| SH-14 | OPEN | Typed publication/recovery outcomes |
| SH-15 | OPEN | Preserve original error and recovery event chain |
| SH-16 | PARTIAL | Checker UTF-8 fixed; executor encoding/runtime tests remain |
| SH-17 | OPEN | Strict typed repair-plan schema and fuzzing |
| SH-18 | OPEN | Authenticated run/plan-bound checkpoint schema |
| SH-19 | OPEN | Dispatch-size guard or immutable plan artifacts |
| SH-20 | OPEN | Explicit independent saved-revision verification |
| SH-21 | UNVERIFIED | Hosted monitor/receiver/watchdog acceptance evidence |
| SH-22 | PARTIAL | New CI discovery guard; retain and verify all other runner guards |
| SH-23 | OPEN | Independently durable retained receipts |
| SH-24 | OPEN | Remove recovery globals and inject per-run dependencies |
| SH-25 | OPEN | Current-head affected-file drift assessment |
| SH-26 | OPEN | Whole-tree/mode/path verification |
| SH-27 | UNVERIFIED | Independent backup restore evidence |
| SH-28 | OPEN | Approved fault model and measured RPO/RTO |
| SH-29 | OPEN | Durable correlation IDs and retry/circuit accounting |
| SH-30 | UNVERIFIED | Credential revocation and human emergency-access drills |

## Available control versus unresolved access
GitHub connector can read code/commits and perform exact approved file writes. Current discovery exposes no Actions run/log/artifact retrieval or ruleset-edit operation. Render is connected, but even workspace discovery was blocked by the tool approval gate in preparation; no service list, deployment, settings, credential, storage or billing operation was performed. Workspace discovery requires a separate exact approval; service/deployment writes need resolved targets and new approvals. No live service is claimed absent or healthy.

Next batch should inspect actual hosted receipts and current real documents, then harden repair-plan validation and the publication state machine. External persistence, credential policy, backups, deployments and disruptive fault drills require selected targets, approved budgets and exact authorization. Never force-reset main or restore outdated story files to resolve an automation failure.
