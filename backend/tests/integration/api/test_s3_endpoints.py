"""S3 destination endpoint creation API tests (FR-DST-02)."""

from fastapi.testclient import TestClient

from .conftest import register_owner
from .test_messages import _sql

S3_URL = "https://s3.example.com"


def test_create_s3_endpoint_seals_credentials_and_checks_ssrf(client: TestClient) -> None:
    owner, _ = register_owner(client)
    app = client.post("/v1/apps", json={"name": "Archive"}, headers=owner).json()["id"]

    blocked = client.post(
        f"/v1/apps/{app}/endpoints",
        json={
            "kind": "s3",
            "url": "https://127.0.0.1:8333",
            "filters": ["*"],
            "s3": {
                "bucket": "hooks",
                "region": "us-east-1",
                "prefix": "events",
                "access_key_id": "ak",
                "secret_access_key": "sk_super_secret",
            },
        },
        headers=owner,
    )
    assert blocked.status_code == 422

    created = client.post(
        f"/v1/apps/{app}/endpoints",
        json={
            "kind": "s3",
            "url": S3_URL,
            "filters": ["*"],
            "s3": {
                "bucket": "hooks",
                "region": "us-east-1",
                "prefix": "events",
                "access_key_id": "ak_public_not_leaked",
                "secret_access_key": "sk_super_secret",
            },
        },
        headers=owner,
    )
    assert created.status_code == 201, created.text
    ep = created.json()
    assert ep["kind"] == "s3"
    assert "sk_super_secret" not in created.text
    assert "ak_public_not_leaked" not in created.text

    [row] = _sql(
        "SELECT kind, destination_ciphertext FROM endpoints WHERE id = $1",
        ep["id"],
    )
    assert row["kind"] == "s3"
    assert row["destination_ciphertext"] is not None
    assert b"sk_super_secret" not in bytes(row["destination_ciphertext"])
