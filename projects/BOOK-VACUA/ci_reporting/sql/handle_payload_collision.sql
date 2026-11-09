-- Run as a NEW statement in the READ COMMITTED transaction after
-- INSERT ... ON CONFLICT ON CONSTRAINT report_evidence_identity_uq
-- DO NOTHING RETURNING evidence_id returned no row.
-- Bind $1-$15 using the driver, never SQL string interpolation.
WITH incoming AS (
    SELECT
        jsonb_build_object(
            'workflow_family', $3::text,
            'scope_key', $4::text,
            'execution_context', $5::text,
            'source_head_sha', $10::text,
            'tested_sha', $11::text,
            'producer_sha', $12::text,
            'schema_version', $13::integer
        ) AS metadata,
        $14::text AS payload_digest,
        $15::jsonb AS payload
),
existing AS (
    SELECT
        e.evidence_id,
        e.payload_digest,
        e.report_payload,
        jsonb_build_object(
            'workflow_family', e.workflow_family,
            'scope_key', e.scope_key,
            'execution_context', e.execution_context,
            'source_head_sha', e.source_head_sha,
            'tested_sha', e.tested_sha,
            'producer_sha', e.producer_sha,
            'schema_version', e.schema_version
        ) AS metadata
    FROM report_evidence AS e
    WHERE e.project_id = $1
      AND e.repository_id = $2
      AND e.run_id = $6
      AND e.run_attempt = $7
      AND e.lane = $8
      AND e.report_slot = $9
    FOR SHARE OF e
),
classified AS (
    SELECT
        e.evidence_id,
        i.metadata,
        i.payload_digest,
        i.payload,
        (
            e.payload_digest IS NOT DISTINCT FROM i.payload_digest
            AND e.report_payload IS NOT DISTINCT FROM i.payload
            AND e.metadata IS NOT DISTINCT FROM i.metadata
        ) AS exact_retry,
        encode(
            digest(
                jsonb_build_object(
                    'fingerprint_version', 1,
                    'metadata', i.metadata,
                    'payload_digest', i.payload_digest,
                    'payload', i.payload
                )::text,
                'sha256'
            ),
            'hex'
        ) AS candidate_fingerprint
    FROM existing AS e
    CROSS JOIN incoming AS i
),
quarantined AS (
    INSERT INTO report_evidence_collisions AS q (
        accepted_evidence_id,
        candidate_fingerprint,
        incoming_payload_digest,
        incoming_metadata,
        incoming_payload
    )
    SELECT
        evidence_id,
        candidate_fingerprint,
        payload_digest,
        metadata,
        payload
    FROM classified
    WHERE NOT exact_retry
    ON CONFLICT ON CONSTRAINT report_evidence_collisions_candidate_uq
    DO UPDATE SET
        last_seen_at = clock_timestamp(),
        submission_count = q.submission_count + 1
    WHERE q.incoming_payload_digest
              IS NOT DISTINCT FROM EXCLUDED.incoming_payload_digest
      AND q.incoming_metadata
              IS NOT DISTINCT FROM EXCLUDED.incoming_metadata
      AND q.incoming_payload
              IS NOT DISTINCT FROM EXCLUDED.incoming_payload
    RETURNING collision_id, accepted_evidence_id, submission_count
)
SELECT
    CASE
        WHEN NOT EXISTS (SELECT 1 FROM classified)
            THEN 'RETRY_REQUIRED'
        WHEN EXISTS (SELECT 1 FROM classified WHERE exact_retry)
            THEN 'DUPLICATE'
        WHEN EXISTS (SELECT 1 FROM quarantined)
            THEN 'IDENTITY_COLLISION'
        ELSE 'COLLISION_KEY_CONFLICT'
    END AS ingestion_outcome,
    (SELECT evidence_id FROM classified) AS accepted_evidence_id,
    (SELECT collision_id FROM quarantined) AS collision_id,
    (SELECT submission_count FROM quarantined) AS conflicting_submission_count,
    false AS process_incoming_report;
