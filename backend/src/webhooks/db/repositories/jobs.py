"""Delivery jobs: the API's cancel (FR-END-09) and the worker's queue (design C.5.6).

LOCK ORDER (DB-15): a transaction that locks rows in more than one table takes them as
endpoints, then delivery_jobs, then delivery_attempts. Row locks are FOR NO KEY UPDATE, so
the KEY SHARE locks of foreign-key checks never wait on them. Every time is the database's
`now()`, so worker clocks never matter. Only `claim` and `claim_job`
set status = 'in_flight' (a test checks).
"""

import builtins
from datetime import timedelta

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from webhooks.core.ids import new_id
from webhooks.domain.delivery import LEASE, Decision, DeliveryInput, Lease, Outcome, Started
from webhooks.domain.delivery_state import TERMINAL_STATUSES
from webhooks.domain.messages import JobSpec
from webhooks.domain.secrets import SealedSecret

# CLAIM 1: lock the endpoints this claim may touch, least recently claimed first; skip any
# another worker holds. `claimable` is false for endpoints that only have leases to settle.
_LOCK_ENDPOINTS = text(
    "SELECT e.id, (e.enabled"
    " AND (e.gate_not_before IS NULL OR e.gate_not_before <= now())"
    " AND (e.breaker_open_until IS NULL OR e.breaker_open_until <= now())) AS claimable"
    " FROM endpoints e WHERE e.tenant_id = current_setting('app.tenant_id')"
    " AND ((e.enabled"
    "   AND (e.gate_not_before IS NULL OR e.gate_not_before <= now())"
    "   AND (e.breaker_open_until IS NULL OR e.breaker_open_until <= now())"
    "   AND EXISTS (SELECT 1 FROM delivery_jobs d"
    "     WHERE d.tenant_id = e.tenant_id AND d.endpoint_id = e.id"
    "     AND ((d.status IN ('pending', 'retrying') AND d.next_attempt_at <= now())"
    "       OR (d.status = 'in_flight' AND d.lease_until < now() AND d.attempt_count < 10))"
    "     AND (NOT e.ordered OR NOT EXISTS (SELECT 1 FROM delivery_jobs earlier"
    "       WHERE earlier.tenant_id = d.tenant_id AND earlier.endpoint_id = d.endpoint_id"
    "         AND COALESCE(earlier.ordering_key, '') = COALESCE(d.ordering_key, '')"
    "         AND earlier.status IN ('pending', 'retrying', 'in_flight')"
    "         AND (earlier.created_at, earlier.seq) < (d.created_at, d.seq)))))"
    "   OR EXISTS (SELECT 1 FROM delivery_jobs d"
    "     WHERE d.tenant_id = e.tenant_id AND d.endpoint_id = e.id"
    "     AND d.status = 'in_flight' AND d.lease_until < now()"
    "     AND (d.attempt_count >= 10 OR NOT e.enabled)))"
    " ORDER BY e.last_claimed_at NULLS FIRST, e.id LIMIT :max_endpoints"
    " FOR NO KEY UPDATE OF e SKIP LOCKED"
)

# CLAIM 2: expired leases that may not be sent again end here: dead after the 10th attempt,
# cancelled on a disabled endpoint. Their open attempt closes as lease_expired.
_SETTLE = text(
    "WITH settled AS ("
    " UPDATE delivery_jobs j"
    " SET status = CASE WHEN e.enabled THEN 'dead' ELSE 'cancelled' END,"
    " cancel_reason = CASE WHEN e.enabled THEN NULL ELSE 'endpoint_disabled' END,"
    " last_error_class = 'lease_expired', lease_owner = NULL, lease_until = NULL,"
    " fencing_token = j.fencing_token + 1, finished_at = now(), updated_at = now()"
    " FROM endpoints e"
    " WHERE e.tenant_id = current_setting('app.tenant_id') AND e.id = ANY(CAST(:locked AS text[]))"
    " AND j.tenant_id = e.tenant_id AND j.endpoint_id = e.id"
    " AND j.status = 'in_flight' AND j.lease_until < now()"
    " AND (j.attempt_count >= 10 OR NOT e.enabled)"
    " RETURNING j.tenant_id, j.id, j.fencing_token - 1 AS old_token)"
    " UPDATE delivery_attempts a SET finished_at = now(), error_class = 'lease_expired'"
    " FROM settled s WHERE a.tenant_id = s.tenant_id AND a.job_id = s.id"
    " AND a.fencing_token = s.old_token AND a.finished_at IS NULL"
)

# CLAIM 3: lease up to the free slots of each claimable endpoint (1 while its gate is
# closed or its breaker is not closed: the half-open probe, FR-DEL-07; with a rate limit, no
# more than its per-second budget less what started or was leased in the last second, FR-END-04;
# shortcut: a job leased and started within the same second counts twice, so the limit errs
# low, never high; a token bucket would be exact), close the attempts of
# taken-over leases, and move every locked endpoint to the back of the rotation (DB-13).
_LEASE = text(
    "WITH budget AS ("
    " SELECT e.tenant_id, e.id AS endpoint_id, e.ordered,"
    " LEAST(:per_endpoint_cap,"
    "   CASE WHEN e.gate_closed_at IS NOT NULL OR e.breaker_state <> 'closed' THEN 1"
    "   ELSE e.max_in_flight END"
    "   - (SELECT count(*) FROM delivery_jobs l"
    "      WHERE l.tenant_id = e.tenant_id AND l.endpoint_id = e.id"
    "      AND l.status = 'in_flight' AND l.lease_until >= now()),"
    # CASE, not COALESCE: it skips both counts when the endpoint has no rate limit
    "   CASE WHEN e.rate_limit IS NULL THEN :per_endpoint_cap ELSE e.rate_limit"
    "   - (SELECT count(*) FROM delivery_attempts r"
    "      WHERE r.tenant_id = e.tenant_id AND r.endpoint_id = e.id"
    "      AND r.started_at > now() - interval '1 second')"
    "   - (SELECT count(*) FROM delivery_jobs n"
    "      WHERE n.tenant_id = e.tenant_id AND n.endpoint_id = e.id"
    "      AND n.status = 'in_flight' AND n.updated_at > now() - interval '1 second')"
    "   END) AS slots"
    " FROM endpoints e WHERE e.tenant_id = current_setting('app.tenant_id')"
    " AND e.id = ANY(CAST(:claimable AS text[]))),"
    " picked AS ("
    " SELECT p.tenant_id, p.id, p.fencing_token AS old_token FROM budget b"
    " CROSS JOIN LATERAL ("
    "   SELECT j.tenant_id, j.id, j.fencing_token FROM delivery_jobs j"
    "   WHERE j.tenant_id = b.tenant_id AND j.endpoint_id = b.endpoint_id"
    "   AND ((j.status IN ('pending', 'retrying') AND j.next_attempt_at <= now())"
    "     OR (j.status = 'in_flight' AND j.lease_until < now() AND j.attempt_count < 10))"
    "   AND (NOT b.ordered OR NOT EXISTS (SELECT 1 FROM delivery_jobs earlier"
    "     WHERE earlier.tenant_id = j.tenant_id AND earlier.endpoint_id = j.endpoint_id"
    "       AND COALESCE(earlier.ordering_key, '') = COALESCE(j.ordering_key, '')"
    "       AND earlier.status IN ('pending', 'retrying', 'in_flight')"
    "       AND (earlier.created_at, earlier.seq) < (j.created_at, j.seq)))"
    "   ORDER BY j.next_attempt_at, j.id LIMIT GREATEST(b.slots, 0)"
    "   FOR NO KEY UPDATE OF j SKIP LOCKED) p),"
    " leased AS ("
    " UPDATE delivery_jobs j SET status = 'in_flight', lease_owner = :worker,"
    " lease_until = now() + :lease, fencing_token = j.fencing_token + 1, updated_at = now()"
    " FROM picked p WHERE j.tenant_id = p.tenant_id AND j.id = p.id"
    " RETURNING j.id, j.message_id, j.endpoint_id, j.fencing_token, j.attempt_count,"
    " j.short_failures, p.old_token),"
    " closed AS ("
    " UPDATE delivery_attempts a SET finished_at = now(), error_class = 'lease_expired'"
    " FROM leased l WHERE a.tenant_id = current_setting('app.tenant_id') AND a.job_id = l.id"
    " AND a.fencing_token = l.old_token AND a.finished_at IS NULL),"
    " touched AS ("
    " UPDATE endpoints e SET last_claimed_at = now(),"
    " breaker_state = CASE WHEN e.breaker_state = 'open' AND e.breaker_open_until <= now()"
    "   THEN 'half_open' ELSE e.breaker_state END"
    " WHERE e.tenant_id = current_setting('app.tenant_id')"
    " AND e.id = ANY(CAST(:locked AS text[])))"
    " SELECT l.id, l.message_id, l.endpoint_id, l.fencing_token, l.attempt_count,"
    " l.short_failures, COALESCE(j.body_size, m.body_size) AS body_size"
    " FROM leased l JOIN delivery_jobs j ON j.tenant_id = current_setting('app.tenant_id')"
    " AND j.id = l.id"
    " JOIN messages m ON m.tenant_id = current_setting('app.tenant_id') AND m.id = l.message_id"
)


class SqlJobRepository:
    def __init__(self, conn: AsyncConnection) -> None:
        self._conn = conn

    async def cancel_waiting(self, endpoint_ids: builtins.list[str], reason: str) -> int:
        result = await self._conn.execute(
            text(
                "UPDATE delivery_jobs SET status = 'cancelled', cancel_reason = :reason,"
                " finished_at = now(), updated_at = now()"
                " WHERE endpoint_id = ANY(CAST(:ids AS text[]))"
                " AND status IN ('pending', 'retrying')"
            ),
            {"ids": endpoint_ids, "reason": reason},
        )
        return result.rowcount

    async def due_tenants(self, limit: int) -> builtins.list[str]:
        """Tenants with work to send or settle, most overdue first (DB-04)."""
        result = await self._conn.execute(
            text("SELECT tenant_id FROM lookup.due_tenants(:limit)"), {"limit": limit}
        )
        return list(result.scalars())

    async def queue_stats(self) -> tuple[dict[str, int], dict[str, int]]:
        result = await self._conn.execute(text("SELECT kind, name, n FROM lookup.queue_stats()"))
        depth: dict[str, int] = {}
        breakers: dict[str, int] = {}
        for row in result:
            (depth if row.kind == "job" else breakers)[row.name] = row.n
        return depth, breakers

    async def claim(
        self, tenant_id: str, worker_id: str, max_endpoints: int, per_endpoint_cap: int
    ) -> builtins.list[Lease]:
        """The three CLAIM statements; the caller's transaction makes them one claim."""
        rows = (await self._conn.execute(_LOCK_ENDPOINTS, {"max_endpoints": max_endpoints})).all()
        locked = [r.id for r in rows]
        if not locked:
            return []
        await self._conn.execute(_SETTLE, {"locked": locked})
        leased = await self._conn.execute(
            _LEASE,
            {
                "locked": locked,
                "claimable": [r.id for r in rows if r.claimable],
                "per_endpoint_cap": per_endpoint_cap,
                "worker": worker_id,
                "lease": LEASE,
            },
        )
        return [
            Lease(
                tenant_id,
                r.id,
                r.message_id,
                r.endpoint_id,
                r.fencing_token,
                r.attempt_count,
                r.short_failures,
                r.body_size,
            )
            for r in leased
        ]

    async def claim_job(self, tenant_id: str, job_id: str, worker_id: str) -> Lease | None:
        """Fenced claim of one job ID (NFR-SCAL-02 Kafka path)."""
        row = (
            await self._conn.execute(
                text(
                    "WITH ep AS ("
                    " SELECT e.tenant_id, e.id, e.ordered, e.max_in_flight,"
                    "   e.gate_closed_at, e.breaker_state, e.rate_limit"
                    " FROM endpoints e JOIN delivery_jobs dj"
                    "   ON dj.tenant_id = e.tenant_id AND dj.endpoint_id = e.id"
                    " WHERE dj.id = :job AND e.enabled"
                    "   AND (e.gate_not_before IS NULL OR e.gate_not_before <= now())"
                    "   AND (e.breaker_open_until IS NULL OR e.breaker_open_until <= now())"
                    " FOR NO KEY UPDATE OF e SKIP LOCKED),"
                    " ok AS ("
                    " SELECT j.tenant_id, j.id, j.fencing_token AS old_token"
                    " FROM ep JOIN delivery_jobs j"
                    "   ON j.tenant_id = ep.tenant_id AND j.endpoint_id = ep.id"
                    " WHERE j.id = :job"
                    "   AND j.status IN ('pending', 'retrying') AND j.next_attempt_at <= now()"
                    "   AND (SELECT count(*) FROM delivery_jobs l"
                    "     WHERE l.tenant_id = ep.tenant_id AND l.endpoint_id = ep.id"
                    "       AND l.status = 'in_flight' AND l.lease_until >= now())"
                    "     < CASE WHEN ep.gate_closed_at IS NOT NULL OR ep.breaker_state <> 'closed'"
                    "       THEN 1 ELSE ep.max_in_flight END"
                    "   AND (ep.rate_limit IS NULL OR ep.rate_limit"  # FR-END-04, as in _LEASE
                    "     - (SELECT count(*) FROM delivery_attempts r"
                    "        WHERE r.tenant_id = ep.tenant_id AND r.endpoint_id = ep.id"
                    "        AND r.started_at > now() - interval '1 second')"
                    "     - (SELECT count(*) FROM delivery_jobs n"
                    "        WHERE n.tenant_id = ep.tenant_id AND n.endpoint_id = ep.id"
                    "        AND n.status = 'in_flight'"
                    "        AND n.updated_at > now() - interval '1 second')"
                    "     > 0)"
                    "   AND (NOT ep.ordered OR NOT EXISTS (SELECT 1 FROM delivery_jobs earlier"
                    "     WHERE earlier.tenant_id = j.tenant_id"
                    "       AND earlier.endpoint_id = j.endpoint_id"
                    "       AND COALESCE(earlier.ordering_key, '') = COALESCE(j.ordering_key, '')"
                    "       AND earlier.status IN ('pending', 'retrying', 'in_flight')"
                    "       AND (earlier.created_at, earlier.seq) < (j.created_at, j.seq)))"
                    " FOR NO KEY UPDATE OF j SKIP LOCKED),"
                    " leased AS ("
                    " UPDATE delivery_jobs j SET status = 'in_flight', lease_owner = :worker,"
                    "   lease_until = now() + :lease, fencing_token = j.fencing_token + 1,"
                    "   updated_at = now()"
                    " FROM ok WHERE j.tenant_id = ok.tenant_id AND j.id = ok.id"
                    " RETURNING j.id, j.message_id, j.endpoint_id, j.fencing_token,"
                    "   j.attempt_count, j.short_failures)"
                    " SELECT l.id, l.message_id, l.endpoint_id, l.fencing_token, l.attempt_count,"
                    "   l.short_failures, COALESCE(j.body_size, m.body_size) AS body_size"
                    " FROM leased l JOIN delivery_jobs j"
                    "   ON j.tenant_id = current_setting('app.tenant_id') AND j.id = l.id"
                    " JOIN messages m"
                    "   ON m.tenant_id = current_setting('app.tenant_id') AND m.id = l.message_id"
                ),
                {"job": job_id, "worker": worker_id, "lease": LEASE},
            )
        ).first()
        if row is None:
            return None
        return Lease(
            tenant_id,
            row.id,
            row.message_id,
            row.endpoint_id,
            row.fencing_token,
            row.attempt_count,
            row.short_failures,
            row.body_size,
        )

    async def start_attempt(self, lease: Lease, worker_id: str) -> Started | None:
        """ATTEMPT START: count the attempt and open its row. None if the lease was lost."""
        count = await self._conn.scalar(
            text(
                "UPDATE delivery_jobs SET attempt_count = attempt_count + 1, updated_at = now()"
                " WHERE id = :job AND status = 'in_flight' AND fencing_token = :token"
                " AND attempt_count < 10 RETURNING attempt_count"
            ),
            {"job": lease.job_id, "token": lease.token},
        )
        if count is None:
            return None
        started_at = await self._conn.scalar(
            text(
                "INSERT INTO delivery_attempts (tenant_id, id, job_id, endpoint_id, attempt_number,"
                " fencing_token, worker_id, started_at) VALUES (current_setting('app.tenant_id'),"
                " :id, :job, :endpoint, :number, :token, :worker, now())"
                " RETURNING started_at"
            ),
            {
                "id": new_id("att"),
                "job": lease.job_id,
                "endpoint": lease.endpoint_id,
                "number": count,
                "token": lease.token,
                "worker": worker_id,
            },
        )
        return Started(count, started_at)

    async def delivery_input(self, lease: Lease) -> DeliveryInput | None:
        row = (
            await self._conn.execute(
                text(
                    "SELECT e.url, COALESCE(j.body, m.body) AS body, t.response_capture,"
                    " (j.body IS NOT NULL) AS job_scoped,"
                    " CASE WHEN j.body IS NOT NULL THEN j.body_nonce ELSE m.body_nonce END"
                    "  AS body_nonce,"
                    " CASE WHEN j.body IS NOT NULL THEN j.body_wrapped_key"
                    "  ELSE m.body_wrapped_key END AS body_wrapped_key,"
                    " CASE WHEN j.body IS NOT NULL THEN j.body_key_id ELSE m.body_key_id END"
                    "  AS body_key_id,"
                    " e.headers_ciphertext, e.headers_nonce,"
                    " e.headers_wrapped_key, e.headers_key_id, j.traceparent,"
                    " e.kind, m.created_at AS msg_created_at, j.ordering_key,"
                    " e.destination_ciphertext, e.destination_nonce,"
                    " e.destination_wrapped_key, e.destination_key_id FROM delivery_jobs j"
                    " JOIN endpoints e ON e.tenant_id = j.tenant_id AND e.id = j.endpoint_id"
                    " JOIN messages m ON m.tenant_id = j.tenant_id AND m.id = j.message_id"
                    " JOIN tenants t ON t.id = j.tenant_id"
                    " WHERE j.id = :job AND j.status = 'in_flight' AND j.fencing_token = :token"
                ),
                {"job": lease.job_id, "token": lease.token},
            )
        ).first()
        if row is None:
            return None
        body = bytes(row.body)
        return DeliveryInput(
            row.url,
            body,
            row.response_capture,
            SealedSecret(body, row.body_nonce, row.body_wrapped_key, row.body_key_id)
            if row.body_nonce is not None
            else None,
            SealedSecret(
                row.headers_ciphertext,
                row.headers_nonce,
                row.headers_wrapped_key,
                row.headers_key_id,
            )
            if row.headers_ciphertext is not None
            else None,
            lease.job_id if row.job_scoped else lease.message_id,
            row.traceparent,
            row.kind,
            row.msg_created_at,
            SealedSecret(
                row.destination_ciphertext,
                row.destination_nonce,
                row.destination_wrapped_key,
                row.destination_key_id,
            )
            if row.destination_ciphertext is not None
            else None,
            row.ordering_key,
        )

    async def originals(self, message_id: str) -> dict[str, str]:
        result = await self._conn.execute(
            text(
                "SELECT DISTINCT ON (endpoint_id) endpoint_id, id FROM delivery_jobs"
                " WHERE message_id = :message ORDER BY endpoint_id, created_at DESC, id DESC"
            ),
            {"message": message_id},
        )
        return {row.endpoint_id: row.id for row in result}

    async def add_replays(
        self,
        message_id: str,
        replay_of: dict[str, str],
        specs: builtins.list[JobSpec] | None = None,
    ) -> builtins.list[tuple[str, str]]:
        jobs = specs or [JobSpec(new_id("job"), endpoint) for endpoint in replay_of]
        if not jobs:
            return []
        await self._conn.execute(
            text(
                "INSERT INTO delivery_jobs (tenant_id, id, message_id, endpoint_id, status,"
                " replay_of_job_id, ordering_key, body, body_size, body_nonce, body_wrapped_key,"
                " body_key_id, last_error_class, finished_at)"
                " SELECT current_setting('app.tenant_id'), r.id, :message, r.endpoint_id,"
                " CASE WHEN r.err IS NULL THEN 'pending' ELSE 'dead' END,"
                " r.replay_of, m.ordering_key, r.body, r.body_size, r.nonce, r.wrapped,"
                " r.key_id, r.err, CASE WHEN r.err IS NULL THEN NULL ELSE now() END"
                " FROM unnest(CAST(:ids AS text[]), CAST(:endpoints AS text[]),"
                " CAST(:replay_of AS text[]), CAST(:bodies AS bytea[]),"
                " CAST(:sizes AS integer[]), CAST(:nonces AS bytea[]),"
                " CAST(:wrapped AS bytea[]), CAST(:key_ids AS text[]), CAST(:errs AS text[]))"
                " AS r(id, endpoint_id, replay_of, body, body_size, nonce, wrapped, key_id, err)"
                " JOIN messages m ON m.tenant_id = current_setting('app.tenant_id')"
                " AND m.id = :message"
            ),
            {
                "message": message_id,
                "ids": [j.id for j in jobs],
                "endpoints": [j.endpoint_id for j in jobs],
                "replay_of": [replay_of[j.endpoint_id] for j in jobs],
                "bodies": [(j.sealed.ciphertext if j.sealed else j.body) for j in jobs],
                "sizes": [j.body_size for j in jobs],
                "nonces": [j.sealed.nonce if j.sealed else None for j in jobs],
                "wrapped": [j.sealed.wrapped_data_key if j.sealed else None for j in jobs],
                "key_ids": [j.sealed.data_key_id if j.sealed else None for j in jobs],
                "errs": [j.failed_error_class for j in jobs],
            },
        )
        return [(j.endpoint_id, j.id) for j in jobs]

    async def renew(self, lease: Lease) -> bool:
        result = await self._conn.execute(
            text(
                "UPDATE delivery_jobs SET lease_until = now() + :lease"
                " WHERE id = :job AND status = 'in_flight' AND fencing_token = :token"
            ),
            {"job": lease.job_id, "token": lease.token, "lease": LEASE},
        )
        return result.rowcount == 1

    async def defer(self, lease: Lease, delay: timedelta) -> bool:
        """T4: back to its waiting state with the same attempt count (FR-SEC-06)."""
        result = await self._conn.execute(
            text(
                "UPDATE delivery_jobs SET"
                " status = CASE WHEN attempt_count = 0 THEN 'pending' ELSE 'retrying' END,"
                " next_attempt_at = now() + :delay, short_failures = 0,"
                " lease_owner = NULL, lease_until = NULL, updated_at = now()"
                " WHERE id = :job AND status = 'in_flight' AND fencing_token = :token"
            ),
            {"job": lease.job_id, "token": lease.token, "delay": delay},
        )
        return result.rowcount == 1

    async def finish_job(self, lease: Lease, decision: Decision, error_class: str | None) -> bool:
        """RECORD 2: the fenced job update; False means a newer claim owns the job."""
        result = await self._conn.execute(
            text(
                "UPDATE delivery_jobs SET status = :status, retry_class = :retry_class,"
                " short_failures = :short_failures,"
                " next_attempt_at = COALESCE(now() + CAST(:delay AS interval), next_attempt_at),"
                " lease_owner = NULL, lease_until = NULL, last_error_class = :error_class,"
                " cancel_reason = :cancel_reason,"
                " finished_at = CASE WHEN :terminal THEN now() END, updated_at = now()"
                " WHERE id = :job AND status = 'in_flight' AND fencing_token = :token"
            ),
            {
                "job": lease.job_id,
                "token": lease.token,
                "status": decision.status.value,
                "retry_class": decision.retry_class.value if decision.retry_class else None,
                "short_failures": decision.short_failures,
                "delay": decision.delay,
                "error_class": error_class,
                "cancel_reason": decision.cancel_reason,
                "terminal": decision.status in TERMINAL_STATUSES,
            },
        )
        return result.rowcount == 1

    async def finish_attempt(self, lease: Lease, started: Started, outcome: Outcome) -> int:
        """RECORD 3: close this worker's attempt; the caller requires exactly one row."""
        result = await self._conn.execute(
            text(
                "UPDATE delivery_attempts SET finished_at = now(), status_code = :status_code,"
                " latency_ms = :latency_ms, error_class = :error_class,"
                " response_excerpt = :excerpt, response_headers_safe = :response_headers"
                " WHERE job_id = :job AND fencing_token = :token AND finished_at IS NULL"
                " AND started_at = :started_at"  # prunes to one partition (DB-08)
            ),
            {
                "job": lease.job_id,
                "token": lease.token,
                "started_at": started.started_at,
                "status_code": outcome.status_code,
                "latency_ms": outcome.latency_ms,
                "error_class": outcome.error.value if outcome.error else None,
                "excerpt": outcome.excerpt,
                "response_headers": outcome.response_headers,
            },
        )
        return result.rowcount

    async def attempt_finished(self, lease: Lease, started: Started) -> bool:
        """After a retried RECORD finds the job gone: did the earlier try commit?"""
        finished = await self._conn.scalar(
            text(
                "SELECT finished_at IS NOT NULL FROM delivery_attempts"
                " WHERE job_id = :job AND fencing_token = :token AND started_at = :started_at"
            ),
            {"job": lease.job_id, "token": lease.token, "started_at": started.started_at},
        )
        return bool(finished)
