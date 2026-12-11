#!/bin/sh
# Creates the login and function roles (design C.5.4). Roles belong to the whole PostgreSQL
# cluster, not to one database, so they are made here rather than in an Alembic migration;
# migration 0001 grants them their privileges. Docker runs this once, on an empty data volume.
# CI runs it against its service container with PGHOST and PGPASSWORD set.
set -eu
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  -v app_pw="$WEBHOOK_APP_PASSWORD" -v worker_pw="$WEBHOOK_WORKER_PASSWORD" <<'SQL'
CREATE ROLE webhook_app LOGIN PASSWORD :'app_pw';          -- API process
CREATE ROLE webhook_worker LOGIN PASSWORD :'worker_pw';    -- worker process
CREATE ROLE webhook_lookup NOLOGIN BYPASSRLS;              -- owns the lookup functions only
SQL
