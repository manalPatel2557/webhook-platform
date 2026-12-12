"""Fix maintain_attempt_partitions: never parse a date from a table that is not a partition
(DB-19).

0003 filtered partitions with `to_date(right(relname, 8), 'YYYYMMDD')` beside the join to
pg_inherits. The planner may evaluate that on every row of pg_class first, so a table such as
`alembic_version` made the function fail. A CASE makes the name check run first.
"""

from alembic import op

revision = "0004"
down_revision = "0003"


def upgrade() -> None:
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    raise NotImplementedError("migrations are forward-only; restore from a backup instead")


STATEMENTS = [
    """CREATE OR REPLACE FUNCTION public.maintain_attempt_partitions(
        today date, days_ahead integer, retention_days integer)
      RETURNS TABLE (action text, partition_name text)
      LANGUAGE plpgsql
      SET search_path = pg_catalog, pg_temp
      AS $$
      DECLARE
        day date;
        old record;
      BEGIN
        IF retention_days NOT BETWEEN 1 AND 90 OR days_ahead NOT BETWEEN 0 AND 31 THEN
          RAISE EXCEPTION 'retention_days must be 1-90 (DR-08) and days_ahead 0-31';
        END IF;

        -- today plus days_ahead future days; existing partitions are left alone
        FOR day IN
          SELECT d::date FROM generate_series(today, today + days_ahead, interval '1 day') d
        LOOP
          partition_name := 'delivery_attempts_' || to_char(day, 'YYYYMMDD');
          IF to_regclass('public.' || partition_name) IS NULL THEN
            EXECUTE format(
              'CREATE TABLE public.%I PARTITION OF public.delivery_attempts'
              ' FOR VALUES FROM (%L) TO (%L)',
              partition_name,
              day::timestamp AT TIME ZONE 'UTC',
              (day + 1)::timestamp AT TIME ZONE 'UTC');
            action := 'created';
            RETURN NEXT;
          END IF;
        END LOOP;

        -- a partition goes once its whole day is older than the retention cutoff
        -- shortcut: DROP briefly locks delivery_attempts; move to DETACH PARTITION CONCURRENTLY
        -- if the NFR-PERF-04 benchmark (M7) shows claims stalling during the drop.
        FOR old IN
          SELECT c.relname FROM pg_inherits i JOIN pg_class c ON c.oid = i.inhrelid
          WHERE i.inhparent = 'public.delivery_attempts'::regclass
            -- CASE, not AND: PostgreSQL may test this on every pg_class row before the join,
            -- and only partition names parse as dates
            AND CASE WHEN c.relname ~ '^delivery_attempts_[0-9]{8}$'
                  THEN to_date(right(c.relname, 8), 'YYYYMMDD') + 1 <= today - retention_days
                END
          ORDER BY c.relname
        LOOP
          EXECUTE format('DROP TABLE public.%I', old.relname);
          action := 'dropped';
          partition_name := old.relname;
          RETURN NEXT;
        END LOOP;
      END $$""",
]
