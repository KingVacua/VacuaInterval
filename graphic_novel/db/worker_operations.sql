-- Parameter placeholders must be bound by the database driver.
-- Claim + attempt record in one statement; commit before running engines.
WITH candidate AS (
 SELECT job_id FROM narrative_runtime.jobs
 WHERE project_id=:project_id AND status IN ('queued','retry_wait')
 AND available_at<=statement_timestamp() AND attempt_count<max_attempts
 ORDER BY priority DESC,available_at,created_at,job_id
 FOR UPDATE SKIP LOCKED LIMIT 1
), claimed AS (
 UPDATE narrative_runtime.jobs j SET status='running',attempt_count=j.attempt_count+1,
 lease_token=gen_random_uuid(),lease_owner=:worker_id,heartbeat_at=statement_timestamp(),
 lease_expires_at=statement_timestamp()+interval '120 seconds',updated_at=statement_timestamp(),finished_at=NULL
 FROM candidate c WHERE j.job_id=c.job_id RETURNING j.*
), recorded AS (
 INSERT INTO narrative_runtime.job_attempts(project_id,job_id,attempt_number,lease_token,worker_id)
 SELECT project_id,job_id,attempt_count,lease_token,lease_owner FROM claimed RETURNING job_id
) SELECT c.* FROM claimed c JOIN recorded r USING(job_id);

-- Heartbeat: zero affected rows means lost ownership.
UPDATE narrative_runtime.jobs SET heartbeat_at=statement_timestamp(),
 lease_expires_at=statement_timestamp()+interval '120 seconds',updated_at=statement_timestamp()
 WHERE project_id=:project_id AND job_id=:job_id AND status='running'
 AND lease_token=:lease_token AND lease_expires_at>statement_timestamp()
 RETURNING lease_expires_at;

-- Complete job and attempt atomically.
WITH completed AS (
 UPDATE narrative_runtime.jobs SET status='succeeded',result=CAST(:result AS jsonb),
 lease_token=NULL,lease_owner=NULL,lease_expires_at=NULL,heartbeat_at=NULL,
 finished_at=statement_timestamp(),updated_at=statement_timestamp()
 WHERE project_id=:project_id AND job_id=:job_id AND status='running'
 AND lease_token=:lease_token AND lease_expires_at>statement_timestamp()
 RETURNING project_id,job_id
), closed AS (
 UPDATE narrative_runtime.job_attempts a SET outcome='succeeded',finished_at=statement_timestamp()
 FROM completed c WHERE a.project_id=c.project_id AND a.job_id=c.job_id
 AND a.lease_token=:lease_token AND a.outcome IS NULL RETURNING a.job_id
) SELECT * FROM closed;

-- Not a full worker. Failure, cancellation and lease-recovery transactions are tracked gaps.
