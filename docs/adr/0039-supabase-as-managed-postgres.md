# ADR-0039: Supabase as a managed PostgreSQL host

Status: Accepted by the author (21 December 2026), not yet tried against a Supabase project. CR-30.
Requirements: DR-11, NFR-SEC-03, FR-DEL-05, FR-DEL-14. Design: C.5.4 (roles and RLS), ADR-0032.

## Context and problem

Running PostgreSQL ourselves means backups, restore drills, upgrades and, for production, high availability
(PRODUCTION-PLAN D2 planned CloudNativePG for that). Supabase runs PostgreSQL for us: backups, point-in-time
recovery and replicas on paid plans, upgrades and monitoring.

Supabase is more than a database (login, an automatic REST API over the `postgres` database, storage).
This ADR uses **only the database**. Our own auth, API keys, RLS, queue and Alembic migrations stay as they are,
so the platform stays self-hostable on any PostgreSQL.

## Decision

| Part | Choice | Why |
| --- | --- | --- |
| Database | A separate database, `webhooks`, in the Supabase project | Supabase's REST API serves only the `postgres` database, so none of our tables can be reached through it. Its own schemas (`auth`, `storage`) stay apart |
| Connection | The **session** pooler, port 5432, `<role>.<project-ref>` user names | The worker holds a session advisory lock (`db/session.py`); the transaction pooler (6543) hands a session to other server connections between transactions, which breaks it. The direct host is IPv6-only on the free plan |
| Roles | The same roles as C.5.4, made by `infra/postgres/init-roles.sh`, run once as Supabase's `postgres` role | Least privilege stays: the API and worker never sign in as `postgres` |
| TLS | `ssl=verify-full` against Supabase's CA (`PGSSLROOTCERT`) | Checks the server, not only encrypts |
| Backups | Supabase's | `backup` and `restore-check` (pg_dump to local files) do not start; DR-11's restore drill runs against a Supabase restore instead |
| Stack | `docker-compose.supabase.yml` on top of `docker-compose.yml` | The default stack is unchanged |

No backend code changes: the URLs already come from `WEBHOOK_*_DATABASE_URL`.

## Alternatives

- **Supabase's whole stack (Auth, REST API, RLS on its login tokens):** a rewrite of auth, tenant context and
  services, and the end of self-hosting. Rejected.
- **The transaction pooler:** more clients per server connection, but breaks the advisory lock. Rejected.
- **CloudNativePG (PRODUCTION-PLAN D2):** still the choice for the Kubernetes deployment; this ADR is the
  managed option for Compose.

## Risks and what to check on the first project

1. `postgres` on Supabase is not a superuser. `init-roles.sh` needs it to create roles with `BYPASSRLS`
   (`webhook_lookup`, `webhook_backup`), grant `pg_read_all_data` and own the new database. The preflight query in the operator guide
   (section 11) shows each of these before anything is changed.
2. Supabase's PostgreSQL version may be newer than the 16 the CI tests use. Run the whole migration chain once
   and the RLS tests against it before relying on it.
3. Pool sizes: the API and worker each open up to 10 connections; the session pooler's pool size (plan setting)
   must be larger than the sum of all processes, or connections wait.
4. Free projects pause after a week without use and have no downloadable backups. Use a paid plan for real customers.
5. Data leaves our own servers: the data processor is Supabase, in the region the project is created in.
