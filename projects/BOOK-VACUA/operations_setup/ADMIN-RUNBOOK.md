# Administration and recovery

Fixed repository KingVacua/VacuaInterval; environment db-hygiene-audit. Default branch
is fetched, not supplied by dispatch input. Only database-hygiene-ci.yml and
database-hygiene-audit.yml are dispatchable. No arbitrary endpoints or shell=True.
Calls have bounded timeout; error text excludes raw CLI output and credentials.
Use authenticated gh on github.com; secrets enter via stdin and are encrypted by gh.
No memory-zeroization, fsync durability or tamperproof reporting claim is made.

## Gates, initially unset/false
HYGIENE_SETUP_ENABLED: read-only hosted metadata/presence inspection.
HYGIENE_SECRET_MAINTENANCE_ENABLED: protected one-secret promotion.
HYGIENE_TASK_LAUNCHER_ENABLED: protected allowlisted dispatch.
DB_HYGIENE_AUDIT_ENABLED: EXISTING actual audit gate, not changed by this toolkit.
No unattended schedule or production deployment is added.

## Protection checks and limits
Guard checks required reviewer presence, self-review prevention, selected branch mode
and exactly one branch policy matching the default branch. It does not establish
reviewer trust, admin bypass, actual approval delivery, plan support, runtime scope
provenance, workflow integrity, database permissions, TLS or network reachability.
Admin bypass is MANUAL_VERIFICATION_REQUIRED. Broader same-name repository/org
secret fallbacks must be reviewed separately. Do not change rules during promotion:
metadata races are not guarded by an atomic GitHub API transaction.
No environment PUT/DELETE or reviewer mutation is implemented; existing rules persist.

## Privileges
Readiness uses ordinary read permissions and may report UNKNOWN for secret metadata.
Secret manager token needs Environments write and Actions read on this repository,
not Administration write. Environment creation/protection-rule mutation is manual.
Task launcher has actions write only for dispatch and does not receive the manager
token. The target workflows retain their own gates. Do not add chaining/retry loops.
GitHub features depend on repository visibility/plan; unsupported controls mean STOP.

## Secret replacement
Preview does not write. Apply overwrites only DB_HYGIENE_AUDIT_DATABASE_URL. It does
not rotate provider credentials. Post-write verification failure means uncertain state:
inspect metadata and test read-only connectivity before retrying. Keep old credentials
securely at the issuer during approved overlap, then revoke separately. No secrets
are auto-deleted. No production credential should enter this toolkit.

## Acceptance
Run isolated unit tests, repository policy scan, real API/grant checks, rejected and
approved environment runs, token-expiry and permission-denial tests, actual PostgreSQL
tests without skips, and notification-delivery checks. Local mocks prove helper logic
only. Workflow YAML requires default-branch registration before manual UI launch.
Existing draft PR failures are not bypassed by installing this candidate.

## Incident/deactivation
Disable feature variables first; revoke compromised/expired management authorization
at issuer; remove staging credential only after consumer review. Preserve reports.
Dispatch submission is not completion. Removing a workflow does not cancel submitted
tasks or undo a stored secret. Reports contain names/timestamps/statuses, not values.
Artifacts retain 7 days; review repository access and any longer retention separately.
No automatic restore, public dashboard or guaranteed paging is supplied.
