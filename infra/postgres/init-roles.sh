#!/bin/sh
# Creates the database roles (design C.5.4, ADR-0032). Roles belong to the whole PostgreSQL
# cluster, not to one database, so they are made here rather than in an Alembic migration;
# migration 0001 grants them their privileges. Docker runs this once, on an empty data volume;
# CI runs it against its service container with PGHOST and PGPASSWORD set. Safe to run again: it
# creates what is missing and resets attributes and passwords to the values below.
#
# POSTGRES_USER is the bootstrap superuser. PostgreSQL 16 never lets that role lose SUPERUSER, so
# webhook_owner must be a different, plain role. Only this script uses the bootstrap role.
set -eu
: "${WEBHOOK_OWNER_PASSWORD:?set WEBHOOK_OWNER_PASSWORD}"
separate_owner=true
if [ "$POSTGRES_USER" = webhook_owner ]; then
  separate_owner=false
  echo "WARNING: webhook_owner is this cluster's bootstrap superuser and cannot be demoted;" \
    "move the data to a new volume (docs/operator-guide.md, 'Upgrading an older volume')" >&2
fi
psql -v ON_ERROR_STOP=1 --no-psqlrc --quiet --single-transaction \
  --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  -v db="$POSTGRES_DB" -v separate_owner="$separate_owner" -v owner_pw="$WEBHOOK_OWNER_PASSWORD" \
  -v app_pw="$WEBHOOK_APP_PASSWORD" -v worker_pw="$WEBHOOK_WORKER_PASSWORD" <<'SQL'
SELECT format('CREATE ROLE %I', r)
FROM unnest(ARRAY['webhook_owner', 'webhook_app', 'webhook_worker', 'webhook_lookup',
                  'webhook_backup']) AS r
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = r) \gexec

ALTER ROLE webhook_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS
  PASSWORD :'app_pw';     -- API process
ALTER ROLE webhook_worker LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS
  PASSWORD :'worker_pw';  -- worker process
ALTER ROLE webhook_lookup NOLOGIN BYPASSRLS;  -- owns the lookup functions only
ALTER ROLE webhook_backup NOLOGIN BYPASSRLS;  -- pg_dump --role: RLS is forced on the owner too
GRANT pg_read_all_data TO webhook_backup;

\if :separate_owner
-- migrations, partitions, restores (CREATEDB: a restore goes into a new database)
ALTER ROLE webhook_owner LOGIN NOSUPERUSER CREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS
  PASSWORD :'owner_pw';
-- INHERIT: migrations replace functions webhook_lookup owns. BYPASSRLS is never inherited.
GRANT webhook_lookup TO webhook_owner WITH INHERIT TRUE, SET TRUE;
GRANT webhook_backup TO webhook_owner WITH INHERIT FALSE, SET TRUE;
ALTER DATABASE :"db" OWNER TO webhook_owner;
\endif
SQL
