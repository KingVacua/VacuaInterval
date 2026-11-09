# CI workflow security audit

Read-only static detection, not complete bypass prevention or a release authorization.

Run: python3 -m unittest discover -s projects/BOOK-VACUA/security_audit -p 'test_*.py' -v
Run: python3 projects/BOOK-VACUA/security_audit/audit.py .github/workflows --report security-results/findings.json

The scanner fails on HIGH findings, unsafe workflow files, no discovered workflows, parse failures, unpinned external actions, privileged low-trust triggers and matched shell interpolation. MEDIUM findings require review; they do not fail this initial gate. No suppressions are installed. Fifteen local fixture tests passed with PyYAML 6.0.2 before preparation. Actual repository/CI results remain separately verified.

Limitations: no complete shell/data-flow analysis, transitive action audit, live settings collection, runtime session tests, secret scan, dependency vulnerability scan or deployment verification. Deployment detection is a name heuristic, not proof of coverage. Full-SHA pinning is not proof a pinned action is safe. The dependency version is pinned but not hash-locked.

The workflow runs candidate-checkout code with a read-only token and no explicit secrets. A PR can change its checker/workflow, so this is not a tamper-proof required policy. A separately trusted policy baseline plus reviewed branch/ruleset configuration is needed for non-bypassable merge enforcement. No required-check settings, environment approvals, Render routes or credentials are configured by these files.

Reports include the tested checkout SHA. Tests and scan run in separate steps; findings and logs upload on failure when available. Treat artifacts as untrusted data, not executable approval. Do not run this PR code in a privileged pull_request_target or workflow_run consumer.
