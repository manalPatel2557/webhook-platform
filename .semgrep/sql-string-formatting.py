# Fixture for `semgrep --test .semgrep`: proves the rule fires (ruleid) and stays quiet (ok).
from sqlalchemy import text


async def cases(conn, op, table, tenant):
    # ruleid: sql-string-formatting
    await conn.execute(text(f"SELECT * FROM {table}"))
    # ruleid: sql-string-formatting
    await conn.execute(text("SELECT * FROM %s" % table))
    # ruleid: sql-string-formatting
    await conn.execute(text("SELECT * FROM {}".format(table)))
    # ruleid: sql-string-formatting
    await conn.execute(text("SELECT * FROM t WHERE tenant_id = '" + tenant + "'"))
    # ruleid: sql-string-formatting
    op.execute(f"DROP TABLE {table}")
    # ruleid: sql-string-formatting
    await conn.exec_driver_sql(f"VACUUM {table}")
    # ok: sql-string-formatting
    await conn.execute(text("SELECT * FROM t WHERE tenant_id = :t"), {"t": tenant})
    # ok: sql-string-formatting
    op.execute("CREATE INDEX i ON t (tenant_id)")
