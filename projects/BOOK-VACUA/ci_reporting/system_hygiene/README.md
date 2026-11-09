# Vacua System Hygiene v0.2.0

Dedicated disposable PostgreSQL databases only; not production maintenance.
One engine for managed pytest schemas, durable registry, leak checks, dry-run planning,
reviewed abandoned-resource recovery and structured reports. No Slack dependency.

From this directory: python -m pip install '.[test]'. Run unit tests with
python -m unittest discover -s tests -p test_unit.py. Run real database tests with
python -m pytest -q tests/test_postgres.py after provisioning the dedicated database
and initializing its registry. Local missing DSN skips database tests; CI missing DSN
fails. Require real tests to run before acceptance.

Opt in via pytest_plugins = ['db_hygiene.pytest_plugin']; see examples.
Use hygiene_db.connect() for every worker session. See docs/RUNBOOK.md and
docs/ARCHITECTURE.md for safety boundaries and administrative procedures.
The separately committed report-evidence SQL is not overwritten by this package.

The existing root database-hygiene-ci.yml runs isolated PostgreSQL CI. The new audit
workflow remains disabled unless DB_HYGIENE_AUDIT_ENABLED=true. No scheduled apply
is shipped. Installation/activation/notification settings are separate operations.

Status: earlier generated-source unit/syntax checks passed locally; this commit
candidate still requires GitHub CI and actual PostgreSQL acceptance. Do not interpret
source generation or a dry-run plan as production readiness or notification delivery.
