-- Worker-kill recovery (NFR-PERF-07, NFR-REL-01/05). The receiver always answers 200, so any job
\if :{?tenant}
\else
\set tenant ''
\endif
-- with more than one attempt in this run was re-attempted because its worker was killed.
\pset footer off
SELECT count(*) AS jobs_reattempted,
       round(max(extract(epoch FROM ok - first))::numeric, 1) AS max_redeliver_s,
       round(avg(extract(epoch FROM ok - first))::numeric, 1) AS avg_redeliver_s,
       sum(deliveries) FILTER (WHERE deliveries > 1) AS duplicate_2xx_deliveries
FROM (SELECT a.job_id, min(a.started_at) AS first,
             min(a.started_at) FILTER (WHERE a.status_code BETWEEN 200 AND 299) AS ok,
             count(*) FILTER (WHERE a.status_code BETWEEN 200 AND 299) AS deliveries,
             count(*) AS attempts
      FROM delivery_attempts a WHERE a.started_at >= :'since' AND (:'tenant' = '' OR a.tenant_id = :'tenant') GROUP BY a.job_id) j
WHERE attempts > 1;
-- accepted -> first 2xx attempt started, every job of the run
SELECT count(*) AS delivered_jobs,
       round(percentile_cont(0.95) WITHIN GROUP (ORDER BY lag)::numeric) AS deliver_p95_ms,
       round(percentile_cont(0.99) WITHIN GROUP (ORDER BY lag)::numeric) AS deliver_p99_ms,
       round(max(lag)::numeric) AS deliver_max_ms
FROM (SELECT extract(epoch FROM min(a.started_at) - m.created_at) * 1000 AS lag
      FROM delivery_attempts a
      JOIN delivery_jobs j ON j.tenant_id = a.tenant_id AND j.id = a.job_id
      JOIN messages m ON m.tenant_id = j.tenant_id AND m.id = j.message_id
      WHERE a.status_code BETWEEN 200 AND 299 AND m.created_at >= :'since' AND (:'tenant' = '' OR m.tenant_id = :'tenant')
      GROUP BY a.job_id, m.created_at) d;
