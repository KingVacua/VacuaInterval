# Administrative runbook

## Install
From projects/BOOK-VACUA/ci_reporting/system_hygiene:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install '.[test]'
```

Administratively provision a dedicated disposable database owned by a NOSUPERUSER
role. Set DB_HYGIENE_ENV=test, DB_HYGIENE_DATABASE to its exact name and
INGRESS_TEST_DATABASE_URL via protected configuration. Never put real DSNs in shell
history/logs/repository files. Configure remote TLS verification and trusted CA in DSN.
Engine does not override TLS. Database/extension creation is not automatic.

```sh
export ALLOW_INGRESS_TEST_DDL=1
db-hygiene init --confirm-database YOUR_TEST_DATABASE
```

Init refuses existing hygiene_control. Upgrade through reviewed migrations; never
delete audit history as rollback. Earlier generated v0.1 is not an installed-schema
migration promise; inspect existing installations before adoption. Engine needs no
pgcrypto; separate ingress SQL may require administrative extension provisioning.

## Fixtures and ingress
Add pytest_plugins = ['db_hygiene.pytest_plugin'] to the relevant conftest.py.
Use hygiene_db.connect() for ALL sessions and explicit connection.transaction().
Keep candidate generation/approved report-evidence parent DDL when replacing older
local schema fixtures. Within managed connections create parent/quarantine tables,
then use fresh managed connections for concurrency tests. Do not install extensions
as application ingestion role. Do not detach workers past fixture lifetime.
The ingress adapter loads ../sql/handle_payload_collision.sql and binds p1..p15;
use Psycopg Jsonb for JSON values. Call as a NEW READ COMMITTED statement after
no-insert. Caller verifies trusted identity and commits quarantine before reporting
it saved. Lifecycle tests do not replace actual ingress/incident/outbox regressions.

## Audit
```sh
unset ALLOW_INGRESS_TEST_DDL
db-hygiene inventory --fail-on-findings --report reports/inventory.json
db-hygiene plan --report reports/plan.json
```

Empty plan does not mean clean: abandoned ACTIVE/unregistered schemas require review.
A separately provisioned SELECT-only auditor can inventory and plan. Example grants:

```sql
GRANT CONNECT ON DATABASE YOUR_TEST_DATABASE TO hygiene_auditor;
GRANT USAGE ON SCHEMA hygiene_control TO hygiene_auditor;
GRANT SELECT ON ALL TABLES IN SCHEMA hygiene_control TO hygiene_auditor;
```

Review effective inherited/default privileges. Do not grant auditor owner membership,
CREATE or registry writes. Test owner remains DDL-capable; flags are not DB permissions.

## Recover abandoned resources
Inspect run state, owner/OID, age and dependencies; stop workers; use test-owner DSN.
Default minimum stale age is 24 hours.

```sh
db-hygiene retire --resource-id RESOURCE_UUID
export ALLOW_INGRESS_TEST_DDL=1
db-hygiene retire --resource-id RESOURCE_UUID --apply --tests-stopped \
  --confirm-database YOUR_TEST_DATABASE
db-hygiene plan --report reports/reviewed-plan.json
```

Review every candidate. Fingerprint binds reviewed data, not authorization. Account
controls and operational approval remain external. Plan expires within one hour.

```sh
db-hygiene apply --plan-file reports/reviewed-plan.json \
  --confirm-plan SHA256_FROM_REVIEWED_REPORT \
  --confirm-database YOUR_TEST_DATABASE --allow-cascade \
  --report reports/cleanup-result.json
db-hygiene inventory --fail-on-findings
```

CASCADE can remove external dependencies. Entire database must be disposable.
Committed DROP cannot be undone by a later rollback. UNKNOWN after commit means
inspect actual state before retrying. Replaced schema requires new review.

## Scheduling
Root CI workflow installs this nested package and uses isolated PostgreSQL service.
It creates no Render resource. Adding files may trigger CI, not merge/deployment.
Audit workflow is off unless DB_HYGIENE_AUDIT_ENABLED=true. Do not activate yet.
Install reviewed package at /opt/db-hygiene/venv and scripts at /opt/db-hygiene/scripts
with administrator-controlled release. Dedicated self-hosted labels: self-hosted, linux,
ingress-maintenance. Never run untrusted PR code on maintenance runner. Restrict
/etc/db-hygiene/audit.env with SELECT-only auditor DSN/test label/DB allowlist. Create
/var/lib/db-hygiene owned by maintenance account; restrict reports and configuration.
Audit runs 03:17 UTC on default branch. Reports isolate run and attempt; artifact
retention 14 days. Rotate/archive host reports separately. Validate manual/next
scheduled run and notifications before setting activation variable. Review pinned
action revisions; lock Python dependency hashes/container digests before wider use.

Cron alternative uses installed cron-audit.sh and protected config, 03:17 host time:

```cron
17 3 * * * /bin/bash /opt/db-hygiene/scripts/cron-audit.sh >> /var/log/db-hygiene.log 2>&1
```

Pre-provision restricted logs/rotation and failure alerting. Do not unintentionally
enable both schedulers. Local flock serializes host audits; DB locks coordinate hosts.
Neither scheduler applies cleanup.

## Alerts without Slack
Use GitHub desktop Actions -> Database hygiene audit -> run summary/artifacts.
Account Settings -> Notifications -> System -> Actions: enable web/email, optionally
failed runs only. Findings intentionally fail audit. Actor/subscription rules govern
recipients; validate controlled failure and scheduled delivery. Not guaranteed paging.
No Slack workspace/token or account-notification changes are included.

## Incidents and acceptance
PASS is not production certification. Busy: inspect active runs, never bypass locks.
Finding: inspect resource/run/owner; mismatch or unregistered means manual review.
Unknown/failed: inspect connectivity, installation, permissions, timeouts and disk.
Hard kills can bypass finalizers; later inventory finds registered leftovers.
Before activation run unit/real DB tests without skips, ingress regressions, audit-role
checks, holder loss, runner termination, DB restart, rollback and delivery tests.
Disable schedules before upgrades/lock-key changes. Retain registry/evidence; revoke
compromised credentials. Valuable-data deletion requires separately tested restore
procedures, not this cleanup tool.
