"""FR-API-01, NFR-OBS-02 and C.8.1: error shape, request IDs, headers, 415, openapi.json."""

import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel, ConfigDict

from webhooks.api.errors import STATUS, field_name
from webhooks.api.main import app as real_app
from webhooks.api.main import create_app
from webhooks.core.errors import WebhookError

_REQUEST_ID = re.compile(r"req_[0-9A-HJKMNP-TV-Z]{26}")


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown fields are rejected (C.8.1)
    name: str
    filters: list[str]


class MissingError(WebhookError):
    code = "not_found"


def _client() -> TestClient:
    app = create_app()

    @app.post("/things")
    def create(body: Body) -> dict[str, str]:
        return {"name": body.name}

    @app.post("/actions")
    def action() -> dict[str, bool]:
        return {"ok": True}

    @app.get("/missing")
    def missing() -> None:
        raise MissingError("No such thing.")

    @app.get("/crash")
    def crash() -> None:
        raise RuntimeError("secret detail that must not leak")

    return TestClient(app, raise_server_exceptions=False)


def _error(response: object) -> dict[str, object]:
    assert hasattr(response, "json")
    body = response.json()
    assert set(body) == {"error"}
    error: dict[str, object] = body["error"]
    return error


def _shared_headers(response: object) -> None:
    headers = response.headers  # type: ignore[attr-defined]
    assert _REQUEST_ID.fullmatch(headers["x-request-id"])
    assert headers["cache-control"] == "no-store"


def test_unknown_route_uses_the_error_shape() -> None:
    response = _client().get("/nowhere")
    assert response.status_code == 404
    error = _error(response)
    assert error["code"] == "not_found"
    assert error["request_id"] == response.headers["x-request-id"]
    _shared_headers(response)


def test_incoming_request_id_is_ignored() -> None:
    response = _client().get("/nowhere", headers={"X-Request-Id": "injected"})
    assert response.headers["x-request-id"] != "injected"
    _shared_headers(response)


def test_success_responses_carry_the_shared_headers() -> None:
    response = _client().post("/things", json={"name": "a", "filters": []})
    assert response.status_code == 200
    _shared_headers(response)


def test_validation_errors_list_each_field() -> None:
    response = _client().post("/things", json={"name": 1, "filters": ["ok", 2], "extra": True})
    assert response.status_code == 422
    error = _error(response)
    assert error["code"] == "validation_failed"
    fields = {(d["field"], d["code"]) for d in error["details"]}  # type: ignore[attr-defined]
    assert fields == {
        ("name", "string_type"),
        ("filters[1]", "string_type"),
        ("extra", "extra_forbidden"),
    }


def test_malformed_json_is_bad_request() -> None:
    response = _client().post(
        "/things", content=b'{"name": ', headers={"Content-Type": "application/json"}
    )
    assert response.status_code == 400
    assert _error(response)["code"] == "bad_request"


@pytest.mark.parametrize("content_type", ["text/plain", "application/x-www-form-urlencoded"])
def test_body_must_be_json(content_type: str) -> None:
    response = _client().post("/things", content=b"name=a", headers={"Content-Type": content_type})
    assert response.status_code == 415
    assert _error(response)["code"] == "unsupported_media_type"
    _shared_headers(response)


def test_json_with_charset_and_bodyless_posts_are_accepted() -> None:
    client = _client()
    response = client.post(
        "/things",
        content=b'{"name": "a", "filters": []}',
        headers={"Content-Type": "application/json; charset=utf-8"},
    )
    assert response.status_code == 200
    assert client.post("/actions").status_code == 200  # no body, no content type needed


def test_platform_errors_map_to_their_status() -> None:
    response = _client().get("/missing")
    assert response.status_code == 404
    assert _error(response)["message"] == "No such thing."


def test_unexpected_errors_never_leak_details() -> None:
    response = _client().get("/crash")
    assert response.status_code == 500
    assert _error(response)["code"] == "internal_error"
    assert "secret detail" not in response.text
    _shared_headers(response)


def test_wrong_method_is_405() -> None:
    response = _client().get("/things")
    assert response.status_code == 405
    assert _error(response)["code"] == "method_not_allowed"


@pytest.mark.parametrize(
    ("loc", "name"),
    [
        (("body", "filters", 1), "filters[1]"),
        (("query", "limit"), "limit"),
        (("body",), "body"),
        (("body", "signing", 0, "scheme"), "signing[0].scheme"),
        (("body", "kind:s3", "s3", "bucket"), "s3.bucket"),  # tagged union branch dropped
    ],
)
def test_field_names(loc: tuple[int | str, ...], name: str) -> None:
    assert field_name(loc) == name


def test_committed_openapi_matches_the_app() -> None:
    committed = json.loads((Path(__file__).parents[3] / "openapi.json").read_text())
    assert committed == real_app.openapi(), "run `make openapi` and commit openapi.json"


def test_every_core_error_code_has_a_status() -> None:
    """C.8.3: an error code missing from STATUS would crash the error handler itself, so the
    client would get a bare 500 without the error shape (found in P1-02 review)."""
    import inspect

    from webhooks.core import errors

    codes = {
        cls.code
        for _, cls in inspect.getmembers(errors, inspect.isclass)
        if issubclass(cls, WebhookError) and cls is not WebhookError
    }
    assert codes - STATUS.keys() == set()
