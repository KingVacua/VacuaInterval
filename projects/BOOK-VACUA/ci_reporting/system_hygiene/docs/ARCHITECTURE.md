# Database hygiene architecture

## Scope
Dedicated disposable test database, trusted clients and maintenance host. Explicit
database name/test label are configuration guards, not environment attestation.
Superusers are rejected. Owner authority is broad; no DROP-only privilege boundary
or cross-schema dependency firewall is provided. Never reuse production credentials.

## Lifecycle
Atomic schema creation and registry insertion. ACTIVE -> REMOVED on normal teardown.
Abandoned ACTIVE -> RELEASED only through explicit old-resource operator retirement.
RELEASED -> REMOVED through reviewed plan. Default stale age 24 hours, batch 20,
plan lifetime at most one hour. Unregistered/mismatched schemas are manual-review
findings, never silently adopted or deleted. No heartbeat is inactivity authority.
Registry/events persist outside test schemas but are owner-modifiable, not tamperproof.

## Coordination
Holder and every worker hold shared session advisory key (74621,1); destructive
maintenance requires exclusive lock. Locks span transactions and close with sessions.
Cooperative protocol only: all clients must participate. Direct sessions required;
transaction pooling is unsupported. Busy means skip, never bypass. Holder loss blocks
new workers; existing workers retain independent locks. Callers must abort on holder
failure; no asynchronous process supervisor is provided. Do not detach worker activity
beyond fixture life or share sandbox across uncontrolled threads.

## Cleanup
Plans bind installation UUID/database/policy/name/OID/owner. SHA detects changes but
is not a signature or approval credential. Apply needs mutation opt-in, exact database
confirmation, reviewed SHA, CASCADE acknowledgement and exclusive lock. Revalidate
every target. DROP/registry update/event commit in one bounded transaction; later
failure rolls back batch. Post-commit verification failure requires inspection.
CASCADE can affect dependencies outside the schema: keep the whole DB disposable.

## Reporting and orchestration
Safe CLI JSON logs; raw database exception text/DSNs omitted. Atomic report rename
does not guarantee disk durability after sudden power loss. Exit 0 completed or
preview, 1 error/unknown, 2 findings when requested, 3 busy. Standard pytest traces
still require care: do not use --showlocals with credentials. Rolled-back success
events are not evidence of saved changes; CLI failure report is separate.
Hosted CI uses isolated PostgreSQL, no production secrets. Self-hosted audit runs
installed reviewed code, never a PR checkout, and is gated off by default. SELECT-only
auditor can inventory/plan. GitHub summaries/artifacts and optional account web/email
notifications replace Slack; no guaranteed paging or account configuration included.

## Remaining gates
Run real PostgreSQL tests, actual ingress regressions, role checks, holder-loss,
runner-kill, mid-batch rollback and notification tests. Dependency ranges and postgres:16
are not full hash/digest locks: review/pin before wider adoption. No HTTP authentication,
provider verification, real incident/outbox implementation, automatic restore, external
approval service or production deployment is provided. No scheduled deletion is enabled.
