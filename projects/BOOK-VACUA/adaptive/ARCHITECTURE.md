# BOOK-VACUA self-adapting workflow architecture v1

## Status and scope
This is an installable bounded CI automation package, not an assertion of a deployed always-on agent. Main baseline inspected: 8b7d01a041f88f536229449da014a997d23510a0. Existing reconciliation diagnostics and owner-gated approved-repair workflows are preserved. No other project section is opened. No repository write occurs from this package's runtime. Normal saved-data changes need no new manual invocation after installation; generated workflow extensions and canon edits remain proposals requiring authorization.

## Components and data flow
Saved GitHub change -> main push trigger or scheduled reconciliation -> pinned source checkout -> prior successful artifact discovery -> strict manifest validation -> deterministic change classifier -> fixed derived outputs and proposed operations -> automated tests -> status/summary -> successful baseline artifact or failure diagnostics.

The collector reads Git tree metadata, not whole story contents. Manifest SHA values describe original file-revision bytes, not filtered Brain content. FILE_REVISION_METADATA is deliberately incompatible with the earlier projected-content snapshot kind. Revision monitoring does not load or leak another Brain section. Source commit receipts bind each manifest to its checkout.

## Source authority
Brain: main:canon/BRAIN.md. Working Bible: main:projects/BOOK-VACUA/WORKING-BIBLE.md, still OPEN. Context rooms: main:contexts/BOOK-VACUA/. Operational anchor/instructions are read from immutable support commit 82228a92ece7e9d46efcb3f82b628fca27b0ab08; changing that support-code pin needs review. Operational state artifacts are derived, not canon. Only allowed main project Markdown/JSON/context/handoff paths and the explicit support anchors are indexed. .github files, secrets and other projects are not ingested as story evidence.

## Schemas and events
schemas.json defines version-1 manifest and event-task envelopes. Runtime validation checks project, kind, revision format, duplicate IDs, scope and limits without an external package. Event tasks contain source ID, before/after revisions, ADDED/CHANGED/REMOVED, fixed operation, proposal/index status and deterministic task ID. These are derived change records, not signed external event messages. Producer authentication relies on GitHub workflow identity and repository access, not a claim inside narrative text. The schema file documents structure; semantic truth still needs review.

## Trigger rules and automatic operations
Main pushes affecting Brain, trusted rules, BOOK-VACUA project files, context rooms, handoffs or this workflow trigger a run. Scheduled slots are 7/22/37/52 minutes past the hour; this is reconciliation, not guaranteed real-time delivery. workflow_dispatch is also available on the default branch. No pull_request_target or untrusted PR privileged execution is used.

Brain changes refresh the revision index and request dependent reassessment. Bible changes refresh metadata and request continuity review. Context records refresh metadata. Template changes request migration review. New recognized-scope concepts request workflow extensions, never executable dynamically generated YAML. Removal requests dependency review, never automatic deletion. The only automatic operations are local manifest/index/plan/status generation, fixed tests and artifact publication. New prose, templates, semantic repairs and new executable workflows are not silently applied.

## Baseline and delivery
The first run establishes observed state without inventing history. Later runs discover the latest successful run of this exact workflow on main in this repository, then recover its uniquely named unexpired baseline artifact using a pinned official action. A missing/expired/ambiguous prior artifact blocks recovery instead of silently resetting history. The bounded discovery window is 30 successful runs; no trusted result in that window is an error if prior successes exist. Retention is 30 days and is not an independent backup. A complete observation ledger/backfill from Git history is future work.

Only a run with passing fixed tests publishes book-vacua-adaptive-state. Failure publishes a separate diagnostics artifact and cannot advance the last successful baseline. Task IDs make repeated comparisons identifiable but are not a distributed exactly-once execution guarantee. GitHub concurrency can coalesce pending runs; latest-state comparison does not preserve every intermediate transition.

## Automated test execution loop
Every trigger runs this package's tests, installed structural-checker self-tests, approved-repair boundary tests and the 40-test story suite at the pinned support revision. A failed command stops the gate; there is no blind auto-fix/retry loop. The full feedback loop is change -> tests -> blocked diagnostics/proposal -> reviewed correction -> next trigger retest. Adaptive test outcomes are visible in status.json and the GitHub step summary. Local package tests do not prove the other suites or hosted run succeeded.

## GitHub exact-write protocol
This runtime has contents:read and actions:read only. It cannot apply a Brain/Bible edit or enable another workflow. To promote a proposed repair: resolve repository/branch/path; retrieve current blob; construct complete exact content and a plan digest; obtain the platform's exact-action approval; invoke the already installed owner-gated repair path only for its supported reviewed plan; reject stale base revisions; read back; preserve the receipt. This package does not dispatch that writer. Approval of this installation is not blanket approval for future unspecified generated changes.

## Security controls
All third-party actions are pinned to full commit SHAs already observed in the repository or resolved upstream. Checkout credentials are not persisted. Tokens are passed only to baseline-discovery/download steps, never to the test shell. Source metadata is never interpolated into commands. Operations are a fixed allowlist; arbitrary shell/prompt-generated execution is absent. Inputs are capped at 1 MiB/500 records, artifact metadata at 4 MiB, subprocess/API deadlines are bounded, redirects from the authenticated API helper are rejected, symlink JSON inputs are refused. Branch protection and independent review remain necessary: repository writers can still modify code/tests. This package does not configure those account-level protections or provide a multi-tenant authorization server.

## Monitoring dashboard
GitHub's run UI and step summary track the executing run. dashboard.json configures phase, tests, counts, source commits, baseline and freshness panels. dashboard.html reads adjacent status.json every 15 seconds when privately served over HTTP. It uses textContent rather than interpreting source text as HTML. The viewer is packaged as an artifact, not publicly deployed. Stale data after 1200 seconds is flagged in the viewer; no pager/email delivery is configured. Real-time cross-session telemetry needs a hosted authenticated service, which is not available through the disconnected Render connector.

## Planner test on the new manifest
The observed Bible change was 72aa2de1d7a9b21200bb60bc10ec31613ea18aa1 -> 8b20d5e5f99e88d8effd659d72330a14e25d6104. With Brain/trusted/support-anchor revisions held at verified values, the planner returned REFRESH_REVISION_INDEX and REQUEST_CONTINUITY_REVIEW. No canon mutation or workflow enablement occurred. This is a live-metadata regression case, not evidence that a model semantically understands the Bible.

## Operational acceptance and rollback
Before marking live: approve exact files, verify saved hashes, observe a hosted successful run/artifact, change a harmless saved test record through approval, verify the derived task and next baseline, exercise failed tests/expired baseline, and verify no canonical files were modified. Schedule timing and Actions allowance are account/provider constraints. Rollback is a reviewed revert/disable of this workflow; preserve artifact receipts and last good state. No live deployment, secret, model call, compression service or chat-ingestion bridge is installed here.
