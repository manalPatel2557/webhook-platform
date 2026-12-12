"""M3 exit check (C.11.4): every route answers as openapi.json says.

Schemathesis generates requests from the contract, valid and invalid, sends them to the real
app and database, and checks each response: no 500s (T16), a documented status, and a body
that matches the documented schema. The calls carry an owner's session, so they reach the
route logic rather than stopping at 401. The schema is read from the running app;
test_foundation already fails if that differs from the committed openapi.json.
"""

import base64
import os
from collections.abc import Iterator
from typing import Any

import pytest
import schemathesis
from fastapi import FastAPI
from fastapi.testclient import TestClient
from hypothesis import HealthCheck, settings
from schemathesis.config import SchemathesisConfig

from webhooks.api.main import create_app

from ..conftest import _url
from .conftest import bearer, fake_resolve, new_email, register

# A schema-valid request may still get 400: a forged cursor is well-formed text the API
# cannot accept (invalid_cursor). 422 stays a failure: valid data must pass validation.
CONFIG = SchemathesisConfig.from_dict(
    {
        "checks": {
            "positive_data_acceptance": {
                "expected-statuses": ["2xx", "400", "401", "403", "404", "409"]
            }
        }
    }
)
SCHEMA = schemathesis.pytest.from_fixture("contract")


@pytest.fixture(scope="module")
def api(database: None, tmp_path_factory: pytest.TempPathFactory) -> Iterator[FastAPI]:
    master_key = tmp_path_factory.mktemp("keys") / "master.key"
    master_key.write_text(base64.b64encode(os.urandom(32)).decode())
    with pytest.MonkeyPatch.context() as env:
        env.setenv("WEBHOOK_APP_DATABASE_URL", _url("APP", "webhooks_test"))
        env.setenv("WEBHOOK_CURSOR_KEY", "test-cursor-key-" + "x" * 32)
        env.setenv("WEBHOOK_MASTER_KEY_FILE", str(master_key))
        yield create_app(None, fake_resolve)


@pytest.fixture(scope="module")
def owner(api: FastAPI) -> dict[str, str]:
    with TestClient(api) as client:
        body = register(client, new_email()).json()
    return bearer(body["session_token"], body["tenant"]["id"])


@pytest.fixture(scope="module")
def contract(api: FastAPI) -> Any:
    schema = schemathesis.openapi.from_asgi("/openapi.json", api, config=CONFIG)
    return schema.exclude(path="/v1/auth/logout")  # would revoke the session the cases use


@SCHEMA.parametrize()
@settings(max_examples=25, deadline=None, suppress_health_check=list(HealthCheck))
def test_api_matches_its_contract(case: schemathesis.Case, owner: dict[str, str]) -> None:
    case.call_and_validate(headers=owner)
