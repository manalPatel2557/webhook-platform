"""The restore test's secret check (DR-11, DR-14, design C.5.8).

The database is shared with other tests, so each test looks only at its own tenant's rows.
"""

import base64
import os
from pathlib import Path

import asyncpg
import pytest

from webhooks.cli import admin
from webhooks.db.session import SqlUnitOfWork
from webhooks.security.encryption import EnvelopeCipher
from webhooks.security.key_provider.local import LocalKeyProvider
from webhooks.services.restore_check import RestoreCheckService

from ..conftest import _url
from .conftest import CIPHER, SECRET, Shop, _signed_endpoint

OTHER_KEY = EnvelopeCipher(LocalKeyProvider(bytes(range(1, 33))))


async def test_dr14_secrets_open_with_the_master_key_they_were_sealed_with(
    owner: asyncpg.Connection, uow: SqlUnitOfWork, shop: Shop
) -> None:
    endpoint = await _signed_endpoint(owner, shop)
    opened, failed = await RestoreCheckService(uow, CIPHER).run()
    assert opened >= 1
    assert not [f for f in failed if f.startswith(shop.tenant)]

    _, failed = await RestoreCheckService(uow, OTHER_KEY).run()  # a lost or wrong master key
    assert f"{shop.tenant}/{endpoint}/v1" in failed


async def test_dr14_an_altered_secret_row_fails(
    owner: asyncpg.Connection, uow: SqlUnitOfWork, shop: Shop
) -> None:
    endpoint = await _signed_endpoint(owner, shop)
    await owner.execute(  # moved to another version: the associated data no longer matches
        "UPDATE endpoint_secrets SET version = 2 WHERE endpoint_id = $1", endpoint
    )
    _, failed = await RestoreCheckService(uow, CIPHER).run()
    assert f"{shop.tenant}/{endpoint}/v2" in failed


async def test_dr11_check_secrets_command_fails_with_the_wrong_key_and_prints_no_secret(
    owner: asyncpg.Connection,
    shop: Shop,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    endpoint = await _signed_endpoint(owner, shop)
    key_file = tmp_path / "master_key"
    key_file.write_text(base64.b64encode(os.urandom(32)).decode())
    monkeypatch.setenv("WEBHOOK_MASTER_KEY_FILE", str(key_file))
    monkeypatch.setenv("WEBHOOK_OWNER_DATABASE_URL", _url("OWNER", "webhooks_test"))

    assert await admin._check_secrets() == 1
    out = capsys.readouterr().out
    assert f"cannot open secret {shop.tenant}/{endpoint}/v1" in out
    assert out.count(endpoint) == 1  # the owner bypasses RLS: each tenant sees only its rows
    assert base64.b64encode(SECRET).decode() not in out
