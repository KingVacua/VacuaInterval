# Graphic novel runtime foundation

Status: installation foundation, not deployed production runtime.

Scope: BOOK-GRAPHIC only. Do not alter canon/BRAIN.md or import other project canon. No story facts are seeded.

Run: python3 graphic_novel/check_gaps.py
Test: python3 -m unittest discover -s graphic_novel/tests
Production gate: python3 graphic_novel/check_gaps.py --production

The normal check reports known implementation gaps without claiming production readiness. The production gate fails until every required capability has verified implementation evidence. Missing interfaces raise MissingCapability, never return fabricated success.

Database: apply db/001_events_jobs.sql to a disposable PostgreSQL 16+ database first. Migration is not yet PostgreSQL-tested. This does not convert or import the earlier SQLite prototypes. Runtime adapters to previous engines are missing and tracked.

Workflow emits errors/warnings and a job-summary report, not repository Issues and not autonomous code edits. Fixes are proposed in gaps.json; approved implementation must add tests and update evidence. GitHub writes, deployments and canon approvals require separate authorization.

Safety: accepted events and initial jobs must be inserted in one transaction; duplicate event IDs must match content hashes; workers need leases and stale-token checks. Intake authenticates source and project before DB writes. authority_claim is untrusted metadata, never authorization. PostgreSQL access roles/RLS, approvals, external-effect idempotency and restore tests remain required.

Persistent service: a network intake service plus durable database plus queue-consuming worker. No Render service, secrets, paid resources, monitoring service or database has been provisioned. Workflows do not read this conversation.

Schema constraints do not enforce every lifecycle transition. Runtime SQL access must be restricted to reviewed transaction paths. Events are append-only for ordinary access, not tamper-proof against database owners. Never store credentials in payloads or logs. Define audited retention before production.
