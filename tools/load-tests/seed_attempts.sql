-- Dataset for the list benchmark (NFR-PERF-04; the design calls it seed_10m.py, a psql script is
-- enough): MESSAGES messages in the given tenant's first application, one succeeded job per
-- endpoint each, one attempt per job. Two endpoints and 500,000 messages give 1M attempts.
-- Throwaway benchmark stacks only. Run as the bootstrap superuser (bypasses RLS):
--   docker compose -p whbench exec -T postgres psql -U webhook_bootstrap -d webhooks \
--     -v tenant=ten_... -v messages=500000 < tools/load-tests/seed_attempts.sql
-- Rows are spread over today so they land in today's attempt partition.
\set ON_ERROR_STOP on
BEGIN;
CREATE TEMP TABLE seed_msg ON COMMIT DROP AS
SELECT 'msg_' || upper(substr(md5(random()::text || g), 1, 26)) AS id,
       date_trunc('day', now()) + random() * (now() - date_trunc('day', now())) AS at
FROM generate_series(1, :messages) g;

INSERT INTO messages (tenant_id, id, application_id, event_type, body, body_size, created_at)
SELECT :'tenant', s.id, a.id, 'bench.event', b.body, octet_length(b.body), s.at
FROM seed_msg s
CROSS JOIN (SELECT id FROM applications WHERE tenant_id = :'tenant' ORDER BY created_at LIMIT 1) a
CROSS JOIN (SELECT convert_to('{"type":"bench.event","timestamp":"2026-12-14T00:00:00Z","data":{}}', 'UTF8') AS body) b;

CREATE TEMP TABLE seed_job ON COMMIT DROP AS
SELECT 'job_' || upper(substr(md5(random()::text || s.id || e.id), 1, 26)) AS id, s.id AS message_id,
       e.id AS endpoint_id, s.at
FROM seed_msg s
JOIN endpoints e ON e.tenant_id = :'tenant' AND e.deleted_at IS NULL
 AND e.application_id = (SELECT id FROM applications WHERE tenant_id = :'tenant' ORDER BY created_at LIMIT 1);

INSERT INTO delivery_jobs (tenant_id, id, message_id, endpoint_id, status, attempt_count,
                           next_attempt_at, created_at, updated_at, finished_at)
SELECT :'tenant', id, message_id, endpoint_id, 'succeeded', 1, at, at, at, at + interval '40 ms'
FROM seed_job;

INSERT INTO delivery_attempts (tenant_id, id, job_id, endpoint_id, attempt_number, fencing_token, worker_id,
                               started_at, finished_at, status_code, latency_ms)
SELECT :'tenant', 'att_' || upper(substr(md5(random()::text || id), 1, 26)), id, endpoint_id, 1, 1, 'seed',
       at + interval '5 ms', at + interval '40 ms', 200, 35
FROM seed_job;
COMMIT;
ANALYZE messages; ANALYZE delivery_jobs; ANALYZE delivery_attempts;
SELECT (SELECT count(*) FROM messages) AS messages, (SELECT count(*) FROM delivery_attempts) AS attempts;
