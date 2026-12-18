"""Operator commands, run as the owner role (design C.1, DB-19).

    python -m webhooks.cli.admin maintain-partitions
    python -m webhooks.cli.admin check-secrets
    python -m webhooks.cli.admin verify-audit
    python -m webhooks.cli.admin set-endpoint-quota TENANT_ID APP_ID QUOTA
    python -m webhooks.cli.admin set-plan TENANT_ID --plan PLAN [limits]

Read WEBHOOK_OWNER_DATABASE_URL; maintain-partitions also WEBHOOK_RETENTION_DAYS (1-90,
default 30, DR-08) and is safe to run any number of times. check-secrets (the restore test,
DR-11, DR-14) also reads WEBHOOK_MASTER_KEY_FILE and exits 1 unless at least one secret
opens and none fails. verify-audit (FR-OPS-02) prints the first broken event of each tenant's
audit chain and exits 1 if any is broken. set-endpoint-quota (FR-END-07) sets how many
endpoints one application may have (1-1000, default 50).
"""

import argparse
import asyncio
import gzip
import os
import sys
from datetime import date
from pathlib import Path

from sqlalchemy.ext.asyncio import create_async_engine

from webhooks.core import config
from webhooks.core.clock import SystemClock
from webhooks.db.repositories.partitions import maintain_attempt_partitions
from webhooks.db.session import SqlUnitOfWork
from webhooks.domain.secrets import archive_context
from webhooks.security import key_provider
from webhooks.security.encryption import EnvelopeCipher
from webhooks.security.s3_client import HttpxObjectStorage
from webhooks.security.ssrf import SsrfGuard
from webhooks.services.audit import AuditService
from webhooks.services.maintenance import ArchiveConfig, archive_object_key, unpack_archive_blob
from webhooks.services.restore_check import RestoreCheckService

DAYS_AHEAD = 7  # DB-19


async def _maintain_partitions() -> None:
    retention_days = int(os.environ.get("WEBHOOK_RETENTION_DAYS", "30"))
    engine = create_async_engine(os.environ["WEBHOOK_OWNER_DATABASE_URL"])
    try:
        async with engine.begin() as conn:  # one transaction: all changes or none
            changes = await maintain_attempt_partitions(
                conn, SystemClock().now().date(), DAYS_AHEAD, retention_days
            )
    finally:
        await engine.dispose()
    for action, partition in changes:
        print(action, partition)


async def _check_secrets() -> int:
    cipher = EnvelopeCipher(key_provider.from_env())
    engine = create_async_engine(os.environ["WEBHOOK_OWNER_DATABASE_URL"])
    try:
        opened, failed = await RestoreCheckService(SqlUnitOfWork(engine), cipher).run()
    finally:
        await engine.dispose()
    for name in failed:
        print("cannot open secret", name)
    print(f"secrets opened: {opened}, failed: {len(failed)}")
    return 0 if opened and not failed else 1  # no secret at all proves nothing


async def _verify_audit() -> int:
    engine = create_async_engine(os.environ["WEBHOOK_OWNER_DATABASE_URL"])
    try:
        report = await AuditService(SqlUnitOfWork(engine)).verify()
    finally:
        await engine.dispose()
    for tenant_id, broken in report:
        if broken == 0:
            print(tenant_id, "BROKEN: events missing from the end of the chain")
        elif broken is not None:
            print(tenant_id, "BROKEN at event", broken)
        else:
            print(tenant_id, "ok")
    return 1 if any(broken is not None for _, broken in report) else 0


async def _set_endpoint_quota(tenant_id: str, app_id: str, quota: int) -> int:
    if not 1 <= quota <= 1000:
        print("quota must be 1-1000")
        return 2
    engine = create_async_engine(os.environ["WEBHOOK_OWNER_DATABASE_URL"])
    try:
        async with SqlUnitOfWork(engine).begin(tenant_id=tenant_id) as repos:
            found = await repos.applications.set_endpoint_quota(app_id, quota)
    finally:
        await engine.dispose()
    print("quota set" if found else "no such application in that tenant")
    return 0 if found else 1


async def _set_plan(
    tenant_id: str,
    plan: str,
    messages: int | None,
    applications: int | None,
    endpoints: int | None,
) -> int:
    if not 1 <= len(plan) <= 32:
        print("plan must be 1-32 characters")
        return 2
    for name, value in (
        ("messages", messages),
        ("applications", applications),
        ("endpoints", endpoints),
    ):
        if value is not None and value < -1:
            print(f"{name} must be >= 0 (or -1 for unlimited)")
            return 2

    def _norm(v: int | None) -> int | None:
        return None if v is None or v == -1 else v

    engine = create_async_engine(os.environ["WEBHOOK_OWNER_DATABASE_URL"])
    try:
        async with SqlUnitOfWork(engine).begin(tenant_id=tenant_id) as repos:
            found = await repos.tenants.set_plan(
                tenant_id,
                plan=plan,
                monthly_message_limit=_norm(messages),
                application_limit=_norm(applications),
                endpoint_limit=_norm(endpoints),
            )
    finally:
        await engine.dispose()
    print("plan updated" if found else "no such active tenant")
    return 0 if found else 1


async def _fetch_archive(tenant_id: str, day_str: str, out_path: str | None) -> int:
    cfg = ArchiveConfig.from_env()
    if cfg is None:
        print("WEBHOOK_ARCHIVE_S3_URL is required", file=sys.stderr)
        return 2
    day = date.fromisoformat(day_str)
    dev_mode = os.environ.get("WEBHOOK_DEV_MODE", "false") == "true"
    guard = SsrfGuard(allow_http=dev_mode or cfg.allow_private, allow_private=cfg.allow_private)
    addr = (await guard.check(cfg.endpoint_url))[0]
    key = archive_object_key(cfg.prefix, tenant_id, day)
    blob = await HttpxObjectStorage().get_object(
        cfg.endpoint_url,
        addr,
        bucket=cfg.bucket,
        region=cfg.region,
        access_key=cfg.access_key,
        secret_key=cfg.secret_key,
        key=key,
    )
    if blob is None:
        print("archive not found:", key, file=sys.stderr)
        return 1
    blob_tenant, blob_date, sealed = unpack_archive_blob(blob)
    if (blob_tenant, blob_date) != (tenant_id, day.isoformat()):
        print("archive metadata mismatch", file=sys.stderr)
        return 1
    cipher = EnvelopeCipher(key_provider.from_env())
    compressed = await cipher.open(sealed, archive_context(tenant_id, day.isoformat()))
    jsonl = gzip.decompress(compressed)
    if out_path:
        Path(out_path).write_bytes(jsonl)
        print(f"wrote {len(jsonl)} bytes to {out_path}")
    else:
        sys.stdout.write(jsonl.decode())
    return 0


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m webhooks.cli.admin")
    commands = parser.add_subparsers(dest="command", required=True)
    part = commands.add_parser(
        "maintain-partitions", help="create and drop delivery_attempts partitions"
    )
    part.add_argument("--interval", type=int, default=0, help="repeat every N seconds (0 = once)")
    commands.add_parser("check-secrets", help="restore test: open every secret with the master key")
    commands.add_parser("verify-audit", help="verify every tenant's audit hash chain")
    quota = commands.add_parser("set-endpoint-quota", help="endpoints allowed per application")
    quota.add_argument("tenant_id")
    quota.add_argument("app_id")
    quota.add_argument("quota", type=int)
    plan_cmd = commands.add_parser("set-plan", help="set a tenant's plan and limits (FR-BIL-02)")
    plan_cmd.add_argument("tenant_id")
    plan_cmd.add_argument("--plan", required=True)
    plan_cmd.add_argument("--messages", type=int, default=None)
    plan_cmd.add_argument("--applications", type=int, default=None)
    plan_cmd.add_argument("--endpoints", type=int, default=None)
    arc = commands.add_parser("fetch-archive", help="download and decrypt one S3 archive day")
    arc.add_argument("tenant_id")
    arc.add_argument("date", help="UTC date YYYY-MM-DD")
    arc.add_argument("--out", default=None, help="output file path (default stdout)")
    args = parser.parse_args(argv)
    keys = config.key_settings() if args.command in ("check-secrets", "fetch-archive") else []
    needed = (
        ["WEBHOOK_ARCHIVE_S3_URL", *keys]
        if args.command == "fetch-archive"
        else ["WEBHOOK_OWNER_DATABASE_URL", *keys]
    )
    config.check(needed)  # FR-OPS-06
    if args.command == "fetch-archive":
        sys.exit(asyncio.run(_fetch_archive(args.tenant_id, args.date, args.out)))
    if args.command == "check-secrets":
        sys.exit(asyncio.run(_check_secrets()))
    if args.command == "verify-audit":
        sys.exit(asyncio.run(_verify_audit()))
    if args.command == "set-endpoint-quota":
        sys.exit(asyncio.run(_set_endpoint_quota(args.tenant_id, args.app_id, args.quota)))
    if args.command == "set-plan":
        sys.exit(
            asyncio.run(
                _set_plan(
                    args.tenant_id,
                    args.plan,
                    args.messages,
                    args.applications,
                    args.endpoints,
                )
            )
        )
    if args.interval > 0:
        asyncio.run(_maintain_loop(args.interval))
    else:
        asyncio.run(_maintain_partitions())


async def _maintain_loop(interval: int) -> None:
    while True:
        await _maintain_partitions()
        await asyncio.sleep(interval)


if __name__ == "__main__":
    main()
