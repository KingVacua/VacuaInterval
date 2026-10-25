-- PostgreSQL 16+ draft migration; not executed against PostgreSQL yet.
BEGIN;
CREATE SCHEMA narrative_runtime;
CREATE TABLE narrative_runtime.projects (
 project_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 project_key text NOT NULL UNIQUE CHECK(length(btrim(project_key))>0),
 approved_revision bigint NOT NULL DEFAULT 0 CHECK(approved_revision>=0),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE TABLE narrative_runtime.events (
 event_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 project_id uuid NOT NULL REFERENCES narrative_runtime.projects(project_id),
 source text NOT NULL CHECK(length(btrim(source))>0),
 source_event_id text NOT NULL CHECK(length(btrim(source_event_id))>0),
 event_type text NOT NULL, schema_version integer NOT NULL CHECK(schema_version>0),
 authenticated_principal text NOT NULL, correlation_id uuid NOT NULL DEFAULT gen_random_uuid(),
 causation_event_id uuid, expected_revision bigint CHECK(expected_revision>=0),
 occurred_at timestamptz, received_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 story_position jsonb, authority_claim text NOT NULL DEFAULT 'proposed' CHECK(authority_claim IN ('approved','proposed','interpretation','unknown')),
 payload jsonb NOT NULL CHECK(jsonb_typeof(payload)='object'),
 payload_sha256 bytea NOT NULL CHECK(octet_length(payload_sha256)=32),
 UNIQUE(project_id,event_id), UNIQUE(project_id,source,source_event_id),
 FOREIGN KEY(project_id,causation_event_id) REFERENCES narrative_runtime.events(project_id,event_id)
);
CREATE INDEX events_project_received ON narrative_runtime.events(project_id,received_at,event_id);
CREATE INDEX events_correlation ON narrative_runtime.events(project_id,correlation_id);
CREATE TABLE narrative_runtime.jobs (
 job_id uuid PRIMARY KEY DEFAULT gen_random_uuid(), project_id uuid NOT NULL REFERENCES narrative_runtime.projects(project_id),
 event_id uuid NOT NULL, handler text NOT NULL, engine_version text NOT NULL,
 configuration_sha256 bytea NOT NULL CHECK(octet_length(configuration_sha256)=32),
 input_revision bigint NOT NULL CHECK(input_revision>=0), dedupe_key text NOT NULL CHECK(length(btrim(dedupe_key))>0),
 correlation_id uuid NOT NULL,
 status text NOT NULL DEFAULT 'queued' CHECK(status IN ('queued','running','retry_wait','succeeded','dead','cancelled')),
 priority smallint NOT NULL DEFAULT 0, available_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 attempt_count integer NOT NULL DEFAULT 0 CHECK(attempt_count>=0), max_attempts integer NOT NULL DEFAULT 5 CHECK(max_attempts BETWEEN 1 AND 100),
 lease_token uuid, lease_owner text, lease_expires_at timestamptz, heartbeat_at timestamptz,
 last_error_code text, last_error_summary text, result jsonb,
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(), updated_at timestamptz NOT NULL DEFAULT clock_timestamp(), finished_at timestamptz,
 UNIQUE(project_id,job_id), UNIQUE(project_id,dedupe_key),
 FOREIGN KEY(project_id,event_id) REFERENCES narrative_runtime.events(project_id,event_id),
 CHECK(attempt_count<=max_attempts),
 CHECK((status='running' AND lease_token IS NOT NULL AND lease_owner IS NOT NULL AND lease_expires_at IS NOT NULL AND heartbeat_at IS NOT NULL) OR (status<>'running' AND lease_token IS NULL AND lease_owner IS NULL AND lease_expires_at IS NULL AND heartbeat_at IS NULL)),
 CHECK((status IN ('succeeded','dead','cancelled'))=(finished_at IS NOT NULL))
);
CREATE INDEX jobs_ready ON narrative_runtime.jobs(priority DESC,available_at,created_at,job_id) WHERE status IN ('queued','retry_wait');
CREATE INDEX jobs_expired ON narrative_runtime.jobs(lease_expires_at) WHERE status='running';
CREATE INDEX jobs_event ON narrative_runtime.jobs(project_id,event_id);
CREATE TABLE narrative_runtime.job_attempts (
 attempt_id uuid PRIMARY KEY DEFAULT gen_random_uuid(), project_id uuid NOT NULL, job_id uuid NOT NULL,
 attempt_number integer NOT NULL CHECK(attempt_number>0), lease_token uuid NOT NULL UNIQUE, worker_id text NOT NULL,
 started_at timestamptz NOT NULL DEFAULT clock_timestamp(), finished_at timestamptz,
 outcome text CHECK(outcome IN ('succeeded','retryable_failure','terminal_failure','lease_expired','cancelled')),
 error_code text, error_summary text, report_uri text,
 UNIQUE(project_id,job_id,attempt_number),
 FOREIGN KEY(project_id,job_id) REFERENCES narrative_runtime.jobs(project_id,job_id),
 CHECK((outcome IS NULL)=(finished_at IS NOT NULL))
);
CREATE FUNCTION narrative_runtime.reject_event_mutation() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'Accepted events are append-only; submit a correction event'; END; $$;
CREATE TRIGGER events_append_only BEFORE UPDATE OR DELETE ON narrative_runtime.events FOR EACH ROW EXECUTE FUNCTION narrative_runtime.reject_event_mutation();
REVOKE ALL ON SCHEMA narrative_runtime FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA narrative_runtime FROM PUBLIC;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA narrative_runtime FROM PUBLIC;
COMMIT;
