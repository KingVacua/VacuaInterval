# BOOK-VACUA diagnostics — initial read-only installation

Status: structural diagnostics, not autonomous reconciliation or a continuously running service.

Run tests: python3 projects/BOOK-VACUA/reconciliation/document_checks.py --self-test
Run current-state audit from repo root: python3 projects/BOOK-VACUA/reconciliation/document_checks.py

The workflow supports workflow_dispatch, relevant pushes and pull requests. Manual runs validate current structure against itself; they are not historical collision comparisons. Push/PR runs compare the recorded event base/head. Missing baseline, missing sources and check failures produce blocked results. No claim of remote freshness is made.

Reports contain error codes, severity, repair recommendations, revision identifiers and automatic_write:false. The checker rejects recognized malformed or duplicate patch headings, missing/duplicate/empty fields, unsupported patch operations/statuses, parent modification, unrelated-section changes and non-append-only Bible changes. LOCKED/RETIRED or deliberate migrations need a separate authorized path. These are conservative structural checks, not semantic truth or creative approval.

No automatic repair, Issues, merge, deployment or canon promotion occurs. Brain patch 0011 remains separately pending. Neither Brain nor Bible is edited by this installation. The earlier local distributed simulation is NOT installed here; full causal reconstruction, durable publication recovery and semantic review remain integration work.

Nine embedded unit tests and two local Git integration scenarios passed before this proposal. GitHub Actions execution must be verified after installation. Workflows have read-only contents permission and no configured production secrets. Independent review/protected required checks are still necessary because candidate code can modify its own tests. A green push check alone does not prevent bad commits. No branch protection is configured here.

