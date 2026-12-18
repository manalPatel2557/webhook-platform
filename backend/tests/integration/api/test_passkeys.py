"""FR-AUTH-02: register a passkey while signed in, then log in with it.

The WebAuthn ceremony itself is the `webauthn` library's; here a fake stands in for it, so
these tests prove the flow around it: single-use challenges bound to the user, the stored
credential and sign count, and the session a passkey login returns.
"""

from typing import Any

from fastapi.testclient import TestClient

from .conftest import bearer, new_email, register


class FakePasskeys:
    """Accepts a credential whose `response` echoes the challenge it was given."""

    def registration_options(
        self, user_id: str, email: str, existing: list[bytes]
    ) -> tuple[bytes, dict[str, Any]]:
        return b"reg-challenge", {"challenge": "reg", "exclude": len(existing)}

    def verify_registration(
        self, credential: dict[str, Any], challenge: bytes
    ) -> tuple[bytes, bytes, int]:
        if credential.get("response") != challenge.decode():
            raise ValueError("bad")
        return credential["rawId"].encode(), b"public-key", 0

    def authentication_options(self) -> tuple[bytes, dict[str, Any]]:
        return b"login-challenge", {"challenge": "login"}

    def credential_id(self, credential: dict[str, Any]) -> bytes:
        return str(credential["rawId"]).encode()

    def verify_authentication(
        self, credential: dict[str, Any], challenge: bytes, public_key: bytes, sign_count: int
    ) -> int:
        if credential.get("response") != challenge.decode() or public_key != b"public-key":
            raise ValueError("bad")
        return sign_count + 1


def _signed_in(client: TestClient) -> str:
    client.app.state.auth._passkeys = FakePasskeys()  # type: ignore[attr-defined]
    token: str = register(client, new_email()).json()["session_token"]
    return token


def _register_passkey(client: TestClient, token: str, raw_id: str) -> None:
    options = client.post("/v1/auth/passkeys/register/options", headers=bearer(token))
    assert options.status_code == 200
    done = client.post(
        "/v1/auth/passkeys/register",
        headers=bearer(token),
        json={
            "challenge_id": options.json()["challenge_id"],
            "credential": {"rawId": raw_id, "response": "reg-challenge"},
        },
    )
    assert done.status_code == 204


def _login(client: TestClient, raw_id: str, response: str = "login-challenge") -> Any:
    options = client.post("/v1/auth/passkeys/login/options").json()
    return client.post(
        "/v1/auth/passkeys/login",
        json={
            "challenge_id": options["challenge_id"],
            "credential": {"rawId": raw_id, "response": response},
        },
    )


def test_a_registered_passkey_logs_in(client: TestClient) -> None:
    import asyncpg

    from ..conftest import _url

    token = _signed_in(client)
    raw_id = new_email()  # unique per test run
    _register_passkey(client, token, raw_id)
    login = _login(client, raw_id)
    assert login.status_code == 200
    me = client.get("/v1/auth/me", headers=bearer(login.json()["session_token"]))
    assert me.status_code == 200

    # P2 FR-AUTH-02: sign_count increases on each login.
    import asyncio

    async def count() -> int:
        conn = await asyncpg.connect(_url("BOOTSTRAP", "webhooks_test").replace("+asyncpg", ""))
        try:
            val: int = await conn.fetchval(
                "SELECT sign_count FROM passkey_credentials WHERE credential_id = $1",
                raw_id.encode(),
            )
            return val
        finally:
            await conn.close()

    assert asyncio.run(count()) == 1
    assert _login(client, raw_id).status_code == 200
    assert asyncio.run(count()) == 2


def test_a_wrong_assertion_or_unknown_passkey_is_refused(client: TestClient) -> None:
    token = _signed_in(client)
    raw_id = new_email()
    _register_passkey(client, token, raw_id)
    assert _login(client, raw_id, response="forged").status_code == 401
    assert _login(client, "unknown-" + raw_id).status_code == 401


def test_a_challenge_works_once(client: TestClient) -> None:
    token = _signed_in(client)
    raw_id = new_email()
    _register_passkey(client, token, raw_id)
    options = client.post("/v1/auth/passkeys/login/options").json()
    body = {
        "challenge_id": options["challenge_id"],
        "credential": {"rawId": raw_id, "response": "login-challenge"},
    }
    assert client.post("/v1/auth/passkeys/login", json=body).status_code == 200
    assert client.post("/v1/auth/passkeys/login", json=body).status_code == 401


def test_registration_needs_a_session_and_its_own_challenge(client: TestClient) -> None:
    token = _signed_in(client)
    assert client.post("/v1/auth/passkeys/register/options").status_code == 401
    other = register(client, new_email()).json()["session_token"]
    challenge = client.post("/v1/auth/passkeys/register/options", headers=bearer(other))
    stolen = client.post(
        "/v1/auth/passkeys/register",
        headers=bearer(token),
        json={
            "challenge_id": challenge.json()["challenge_id"],
            "credential": {"rawId": new_email(), "response": "reg-challenge"},
        },
    )
    assert stolen.status_code == 400
