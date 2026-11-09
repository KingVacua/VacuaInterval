# Coordinated CI evidence

The existing Storyflow entry workflow coordinates independent security, regression and freshness lanes, then a same-run evidence gate. Former security and freshness entry workflows become reusable workflow_call lanes to avoid separately launching the same lanes for each event. No policy, failed test, story finding or stale checkpoint is suppressed.

Every lane runs reporting self-tests, writes per-test JSON and JUnit, bounded diagnostic details, stable test/status fingerprints, logs and a Markdown summary. Test counts differ from JUnit case counts when failing subtests or synthetic pipeline errors are present. Required suite minima are preserved and extended across all six committed Storyflow test modules. Skips and expected failures prevent a passing lane.

The report gate treats missing, duplicate, malformed, wrong-run/attempt/SHA evidence and unsuccessful upstream jobs as failures. Artifacts are parsed as data only; no downloaded code is run. Reports and summaries are diagnostics, not authenticated approval or deployment authorization. Candidate code can still modify its own workflow/reporting; no branch rules or protected external policy are installed.

`python3 projects/BOOK-VACUA/ci_reporting/report.py compare previous.json current.json --out comparison.json` computes new, persistent and absent failure fingerprints. Absence is not proof a defect was repaired. Automatic cross-run history retrieval and durable history storage are not installed. Artifacts retain evidence for 14 days, not permanently. Log redaction covers selected recognizable credentials, not every possible secret; do not put secrets in tests or test fixtures.

This package preserves push and PR triggers. Centralization removes independently triggered security/freshness copies, but push/PR event admission and duplicate heavy-work suppression remain a separate follow-up. Other repository workflows remain independent. Reusable checks may have different displayed contexts; inspect actual check identities before configuring required checks.

No revision-test reconciliation, ledger change, review-registry advance, story resolution, main merge, deployment, secret change or environment policy change occurs in this package. Local reporting-unit tests do not establish real suite or CI success.
