# Staged evidence collision quarantine

These files preserve the reviewed PostgreSQL design. They are NOT an executed migration, an installed database, a complete incident schema, a runtime ingestion integration or a passing SQL integration suite. No workflow automatically executes them.

## Prerequisites
- An approved PostgreSQL database and selected supported version.
- An existing report_evidence table with evidence_id UUID primary/unique key and the columns used by the handler.
- NOT NULL execution identity fields and UNIQUE constraint report_evidence_identity_uq on (project_id, repository_id, run_id, run_attempt, lane, report_slot).
- Lowercase 64-character hexadecimal SHA-256 payload digests. Fingerprint version 1 uses database-local jsonb text serialization, not an authenticity signature or cross-version canonical format.
- Trusted ingestion authentication/project authorization and verified provider metadata. Caller JSON cannot establish authority.
- Payload/schema/size limits, restricted quarantine access and explicit ingestion-role permissions reviewed before execution. These SQL files alone do not implement those controls.

## Parameters
$1 project_id; $2 repository_id; $3 workflow_family; $4 scope_key; $5 execution_context; $6 run_id; $7 run_attempt; $8 lane; $9 report_slot; $10 source_head_sha; $11 tested_sha; $12 producer_sha; $13 schema_version integer; $14 payload_digest text; $15 report_payload jsonb. Use parameter binding, not interpolation.

## Integration
1. Validate input and its trusted envelope. Begin a READ COMMITTED transaction.
2. Attempt the parent report insert with ON CONFLICT ON CONSTRAINT report_evidence_identity_uq DO NOTHING RETURNING evidence_id.
3. If inserted, process incident transitions/outbox in the same transaction, or enqueue processing durably in that transaction.
4. If no row returned, execute handle_payload_collision.sql as a NEW statement with the same parameters. It never updates accepted evidence.
5. DUPLICATE: return existing identity; do not process again. IDENTITY_COLLISION: commit quarantine then reject incoming evidence from processing. RETRY_REQUIRED: bounded retry or retryable response. COLLISION_KEY_CONFLICT: fail closed and escalate; do not infer a recorded quarantine row.
6. Do not raise an application exception that rolls back the quarantine record while claiming it was saved. If the enclosing transaction must roll back, preserve discrepancy through a separately durable audit transaction.

The handler always returns process_incoming_report=false. This handler is only for the no-insert branch. submission_count counts attempts of a conflicting candidate, not CI failure recurrence. Repeated candidates update only quarantine counters/timestamps. Original accepted rows and first_seen_at are retained.

## Before activation
Test exact retry; altered payload; altered metadata; repeated collision; distinct conflicting candidates; concurrent same-identity submissions; unavailable parent; lock/retry behavior; transaction rollback; quarantine permissions; payload limits; no processing after collision. Run on real PostgreSQL with representative parent DDL. No such database validation has yet been performed.

Do not apply a destructive rollback that deletes collision evidence. Reverse application wiring separately and retain audit records under an approved retention policy. pgcrypto extension installation needs an approved migration role; application ingestion must not receive extension/DDL privileges.
