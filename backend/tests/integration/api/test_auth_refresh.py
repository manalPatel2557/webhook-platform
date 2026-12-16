"""Refresh tokens end to end (FR-AUTH-03): rotation, reuse revokes the family, logout."""

from fastapi.testclient import TestClient

from .conftest import bearer, register_owner


def test_refresh_rotates_and_reuse_revokes_the_family(client: TestClient) -> None:
    _, body = register_owner(client)
    first = body["refresh_token"]
    assert first.startswith("whr_")
    rotated = client.post("/v1/auth/refresh", json={"refresh_token": first})
    assert rotated.status_code == 200, rotated.text
    second = rotated.json()
    assert second["refresh_token"] != first
    access = bearer(second["session_token"])
    assert client.get("/v1/auth/me", headers=access).status_code == 200

    reused = client.post("/v1/auth/refresh", json={"refresh_token": first})
    assert reused.status_code == 401
    # the whole family is gone: the newer refresh token and both access tokens
    assert (
        client.post("/v1/auth/refresh", json={"refresh_token": second["refresh_token"]}).status_code
        == 401
    )
    assert client.get("/v1/auth/me", headers=access).status_code == 401
    assert client.get("/v1/auth/me", headers=bearer(body["session_token"])).status_code == 401


def test_logout_ends_the_refresh_token_too(client: TestClient) -> None:
    _, body = register_owner(client)
    assert client.post("/v1/auth/logout", headers=bearer(body["session_token"])).status_code == 204
    assert (
        client.post("/v1/auth/refresh", json={"refresh_token": body["refresh_token"]}).status_code
        == 401
    )
