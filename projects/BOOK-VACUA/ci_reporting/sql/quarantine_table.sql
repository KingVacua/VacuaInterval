-- STAGED DDL: not executed or automatically wired to CI/deployment.
-- Requires existing report_evidence with UUID evidence_id primary/unique key.
-- Requires approved extension privileges and database-specific migration review.
CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE report_evidence_collisions (
    collision_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    accepted_evidence_id uuid NOT NULL
        REFERENCES report_evidence (evidence_id) ON DELETE RESTRICT,
    candidate_fingerprint text NOT NULL
        CHECK (candidate_fingerprint ~ '^[0-9a-f]{64}$'),
    incoming_payload_digest text NOT NULL
        CHECK (incoming_payload_digest ~ '^[0-9a-f]{64}$'),
    incoming_metadata jsonb NOT NULL
        CHECK (jsonb_typeof(incoming_metadata) = 'object'),
    incoming_payload jsonb NOT NULL,
    disposition text NOT NULL DEFAULT 'QUARANTINED'
        CHECK (disposition = 'QUARANTINED'),
    first_seen_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    last_seen_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    submission_count bigint NOT NULL DEFAULT 1
        CHECK (submission_count > 0),
    CONSTRAINT report_evidence_collisions_candidate_uq
        UNIQUE (accepted_evidence_id, candidate_fingerprint)
);
