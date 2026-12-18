-- Delivery figures for a benchmark run (NFR-PERF-03, NFR-PERF-06), measured from the database
-- because V1.0 has no metrics (CR-05). Run as the bootstrap superuser (RLS binds the owner), with the run's start time:
--   docker compose -p whbench exec -T postgres psql -U webhook_bootstrap -d webhooks \
--     -v since="2026-12-14 15:00:00+00" < tools/load-tests/delivery.sql
-- queue latency: message accepted -> first attempt started (per job, i.e. per endpoint)
-- HTTP latency: the attempt's request time as the worker measured it (latency_ms)
-- Optional: -v tenant=ten_... filters to one tenant (the bootstrap role bypasses RLS).
\if :{?tenant}
\else
\set tenant ''
\endif
\pset footer off
SELECT count(*) AS first_attempts,
       round(percentile_cont(0.50) WITHIN GROUP (ORDER BY lag)::numeric, 1) AS queue_p50_ms,
       round(percentile_cont(0.95) WITHIN GROUP (ORDER BY lag)::numeric, 1) AS queue_p95_ms,
       round(percentile_cont(0.99) WITHIN GROUP (ORDER BY lag)::numeric, 1) AS queue_p99_ms,
       round(max(lag)::numeric, 1) AS queue_max_ms
FROM (SELECT extract(epoch FROM a.started_at - m.created_at) * 1000 AS lag
      FROM delivery_attempts a
      JOIN delivery_jobs j ON j.tenant_id = a.tenant_id AND j.id = a.job_id
      JOIN messages m ON m.tenant_id = j.tenant_id AND m.id = j.message_id
      WHERE a.attempt_number = 1 AND m.created_at >= :'since' AND (:'tenant' = '' OR m.tenant_id = :'tenant')) first_attempts;

SELECT count(*) AS attempts,
       percentile_cont(0.50) WITHIN GROUP (ORDER BY latency_ms) AS http_p50_ms,
       percentile_cont(0.95) WITHIN GROUP (ORDER BY latency_ms) AS http_p95_ms,
       percentile_cont(0.99) WITHIN GROUP (ORDER BY latency_ms) AS http_p99_ms,
       count(*) FILTER (WHERE status_code IS NULL OR status_code NOT BETWEEN 200 AND 299) AS failed
FROM delivery_attempts WHERE started_at >= :'since' AND (:'tenant' = '' OR tenant_id = :'tenant');

SELECT status, count(*) AS jobs FROM delivery_jobs
JOIN messages m ON m.tenant_id = delivery_jobs.tenant_id AND m.id = delivery_jobs.message_id
WHERE m.created_at >= :'since' AND (:'tenant' = '' OR m.tenant_id = :'tenant') GROUP BY status ORDER BY status;

SELECT (SELECT count(*) FROM messages) AS messages_stored,
       (SELECT count(*) FROM delivery_attempts) AS attempts_stored;
