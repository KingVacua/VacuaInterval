# Brain/Bible validator property testing

Scope: document_checks.inspect() only, using synthetic documents. No Brain/Bible edits, repair execution, source-code changes, production credentials or GitHub writes are performed by this suite. This is not the separate round-trip receipt validator or a publication/crash-recovery harness.

Install and run from repository root (Python 3.12 in CI):

```sh
python -m pip install -r projects/BOOK-VACUA/reconciliation/property_tests/requirements.txt
python projects/BOOK-VACUA/reconciliation/property_tests/run_properties.py
```

The book_ci profile requests up to 100 examples per property with deterministic generation. book_explore requests up to 500 with nondeterministic generation; select it in manual workflow dispatch or set BOOK_PROPERTY_PROFILE=book_explore locally. Finite strategies and shrinking mean actual invocation counts differ. No timing deadline is enforced per example; the workflow has a ten-minute total timeout.

Hypothesis 6.170.11 is pinned. Transitive dependencies are not hash-locked; Python patch versions and runner images can change. Logs and receipts record runtime versions; reproduce failures with the same code/runtime/dependencies. print_blob=True emits reproduction decorators when supported; preserve minimized counterexamples as ordinary regression fixtures. Both profiles disable the example database, so replay comes from artifacts or checked-in regressions, not a persistent local database.

Sixteen properties cover valid append, unchanged documents, parent edits, scope changes, Bible rewrite/append, duplicate IDs/fields, missing fields, promotion, cross-project records, unknown patch fields, section authority metadata, index consistency, determinism and invalid boundaries. Required discovery checks reject fewer than 16 tests or missing critical names. Skips are not treated as successful validation.

Known gaps remain ordinary failing assertions: unknown patch fields, authority metadata and index consistency. Against document_checks blob f0b11800fd8f31b69eb92b5f85cd2ec93d466e17 these are expected to expose defects. They are NOT skipped, xfailed or converted into passes. Installing this suite may make its new CI check red until the production validator is repaired. This setup does not fix those defects or configure required branch checks.

The suite was syntax-checked during preparation. Full property execution was unavailable in the preparation environment because Hypothesis was not installed and network package installation was unavailable. Do not treat prepared code as a passed local suite. Hosted execution remains to be observed after installation.

The dedicated property_tests directory keeps the Hypothesis dependency separate from existing stdlib repair test discovery. Workflow permissions are contents:read and checkout credentials are not persisted. Dependency installation requires access to the package registry; tests themselves use only synthetic in-memory inspect() calls. The workflow uploads synthetic failure logs and a JSON receipt on a best-effort basis. No secrets are intentionally included. If installation or startup fails, a receipt may not exist; inspect the failed step rather than claiming PASS.

Next coverage increments: strict repair-plan JSON properties, generated stateful publication/recovery, network/storage fault injection, independent policy oracle and sandbox drills. This first suite does not prove authorization, synchronization, durable restoration or full fault-tolerance.
