"""Restore test: every stored signing secret opens with the loaded master key (DR-11, DR-14).

Run against a database restored from a backup, with the recovered master key (C.5.8): a
release is blocked until this passes. Reports IDs only, never secret material (FR-OPS-07).
"""

from webhooks.domain.ports import SecretCipher, UnitOfWork
from webhooks.domain.secrets import context


class RestoreCheckService:
    def __init__(self, uow: UnitOfWork, cipher: SecretCipher) -> None:
        self._uow = uow
        self._cipher = cipher

    async def run(self) -> tuple[int, list[str]]:
        """How many secrets opened, and `tenant/endpoint/vN` for each one that did not."""
        async with self._uow.begin() as repos:
            tenants = await repos.maintenance.tenants()
        opened, failed = 0, []
        for tenant_id, _ in tenants:
            async with self._uow.begin(tenant_id=tenant_id) as repos:
                versions = await repos.secrets.all_versions()
            for endpoint_id, v in versions:
                try:
                    await self._cipher.open(v.sealed, context(tenant_id, endpoint_id, v.version))
                    opened += 1
                except Exception:  # wrong master key (ValueError) or altered row (InvalidTag)
                    failed.append(f"{tenant_id}/{endpoint_id}/v{v.version}")
        return opened, failed
