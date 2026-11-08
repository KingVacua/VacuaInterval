# BOOK-VACUA production-readiness delivery

Status: implementation in progress; not production-complete.
Scope: BOOK-VACUA only. No story-canon changes.
Baseline: e6ab5984f1ee26f3c74eae833144798082ffe183.
Branch: book-vacua/production-readiness-20261103.

## Slice 1: authentication interoperability
This commit changes only Guard behavior: authentication scheme spelling is
case insensitive; token bytes remain case sensitive. HTTP 401 includes a Bearer
challenge. Missing/malformed server configuration remains HTTP 503. Duplicate
Authorization headers, invalid keys and out-of-bounds keys remain denied.
No key, permission, source allowlist, dependency, deployment or tool surface changes.
This is static-bearer interoperability, not OAuth certification.

Validation at preparation: 25 unchanged bridge-core tests plus 12 new runtime
authentication tests passed in a sandbox (Python 3.12.8; 37 tests in 0.109s).
Original bridge_core.py, test_bridge_core.py and keygen.py were reconstructed
from fetched contents and matched their Git blob hashes before execution.
Only bridge-core tests and new auth tests ran here: not all bridge tests,
not Python 3.13, not the real SDK/HTTP transport, not a deployed-service test.
Existing pull-request CI discovers test_*.py under bridge, uses Python 3.13,
checks pinned dependencies, builds the snapshot and runs smoke.py. Its results
must be inspected after publication; none are claimed for this commit candidate.

## Remaining delivery gates
- SEC-01: refresh/review/approve/merge PR #8; do not enable a writer first.
- AUTH-01: trusted exact-write approval issuance, durable atomic claim,
  revocation, stale-base enforcement and replay/crash recovery.
- DB-01: publish/review the pool with exclusive leases, configuration,
  busy/checkout/deadline metrics, cleanup and commit-failure tests.
- HTTP-01: bounded authenticated admission and deadline middleware;
  preserve capacity until timed-out work actually finishes.
- MCP-01: supported-version real SDK transport, auth-negative, Origin/Host,
  notifications, overload and shutdown tests on the exact patched server.
- PERF-01: retain adverse 256-thread results; compare bounded fresh/pooled
  connections and measure queue wait, service latency and hosted limits.
- DELIVERY-01: approved proposal -> durable save -> digest/revision read-back;
  retain conflicts, lost-response reconciliation and exhausted retries.
- SESSION-01: ordered/checksummed delivery, acknowledgment and replay;
  demonstrate receipt in two real enrolled Perplexity sessions.
- STORY-01: retrieve revision-pinned Bible, scoped Brain, timeline, scene,
  character knowledge/state and unresolved conflicts before composition.
- STORY-02: validate time order and supported causal changes; mark affected
  scenes/panels stale instead of silently resolving story conflicts.
- ART-01: locate and archive approved reference assets with IDs/revisions;
  reuse BOV-VIS-001 and BOOK-VACUA-PANEL/1.0, not a second canon master.
- ART-02: bind briefs to source/style references and inspect actual artwork
  for likeness, anatomy, wardrobe/props, lighting, palette and lettering drift.
- REPO-01: certify only explicitly named repositories with scoped adapters;
  no generic authority expansion or unrelated token passthrough.
- OPS-01: reviewed PR/CI, approved merge, deployment/source verification,
  durable-storage eligibility, rollback and restore; no assumed paid services.
- E2E-01: writing -> approval -> save -> second-session retrieval -> panel
  brief -> artwork review -> correction propagation, including restart/replay.

## Authority and completion rules
A passing unit test is not installation, deployment or end-to-end acceptance.
The bridge remains read-only in this slice. Capture, save, editorial integration
and canon approval remain distinct. Only the owner approves LOCKED/RETIRED
changes. Do not promise automatic capture of arbitrary chats or flawless image
consistency. Missing essential story facts or reference artwork block readiness.
Approved visual identity: cinematic painterly realism with naturalistic anatomy,
tactile weathered surfaces and atmospheric depth. Scene mood may vary while
preserving the identity; exact visual details require approved image references.
