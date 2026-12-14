"""The API fails closed (NFR-SEC-06): missing security config stops start-up, and no option,
development mode included, turns authentication off.

Nothing here reaches PostgreSQL: the engine connects lazily, and these paths stop first.
"""

import base64
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from webhooks.api.main import create_app


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> pytest.MonkeyPatch:
    master_key = tmp_path / "master.key"
    master_key.write_text(base64.b64encode(os.urandom(32)).decode())
    monkeypatch.setenv("WEBHOOK_APP_DATABASE_URL", "postgresql+asyncpg://u:p@127.0.0.1:1/db")
    monkeypatch.setenv("WEBHOOK_CURSOR_KEY", "k" * 32)
    monkeypatch.setenv("WEBHOOK_MASTER_KEY_FILE", str(master_key))
    return monkeypatch


@pytest.mark.parametrize("name", ["WEBHOOK_MASTER_KEY_FILE", "WEBHOOK_CURSOR_KEY"])
def test_missing_security_config_stops_start_up(env: pytest.MonkeyPatch, name: str) -> None:
    env.delenv(name)
    with pytest.raises(KeyError, match=name), TestClient(create_app()):
        pass


def test_short_cursor_key_stops_start_up(env: pytest.MonkeyPatch) -> None:
    env.setenv("WEBHOOK_CURSOR_KEY", "k" * 31)
    with pytest.raises(RuntimeError, match="WEBHOOK_CURSOR_KEY"), TestClient(create_app()):
        pass


def test_unreadable_master_key_file_stops_start_up(env: pytest.MonkeyPatch, tmp_path: Path) -> None:
    env.setenv("WEBHOOK_MASTER_KEY_FILE", str(tmp_path / "missing.key"))
    with pytest.raises(FileNotFoundError), TestClient(create_app()):
        pass


def test_development_mode_still_needs_a_credential(env: pytest.MonkeyPatch) -> None:
    env.setenv("WEBHOOK_DEV_MODE", "true")  # relaxes only the https rule (FR-END-10)
    with TestClient(create_app()) as client:
        for path in ("/v1/apps", "/v1/api-keys", "/v1/auth/me"):
            response = client.get(path)
            assert response.status_code == 401, path
            assert response.json()["error"]["code"] == "unauthenticated"
