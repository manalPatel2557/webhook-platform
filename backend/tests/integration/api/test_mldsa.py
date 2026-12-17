"""ML-DSA-65 endpoint secret rotation and signing integration tests (FR-SEC-08)."""

import base64

from fastapi.testclient import TestClient

from .conftest import register_owner
from .test_messages import _sql

URL = "https://hooks.example.com/pq"


def test_rotate_to_mldsa65_stores_1952_byte_public_key_and_never_exposes_seed(
    client: TestClient,
) -> None:
    owner, _ = register_owner(client)
    app = client.post("/v1/apps", json={"name": "PQ"}, headers=owner).json()["id"]
    ep = client.post(
        f"/v1/apps/{app}/endpoints", json={"url": URL, "filters": ["*"]}, headers=owner
    ).json()["id"]

    rotated = client.post(
        f"/v1/apps/{app}/endpoints/{ep}/secret/rotate",
        json={"scheme": "mldsa65"},
        headers=owner,
    )
    assert rotated.status_code == 200, rotated.text
    sec = rotated.json()
    assert (sec["version"], sec["scheme"], sec["secret"]) == (2, "mldsa65", None)
    assert sec["public_key"].startswith("whpk_")
    raw_pub = base64.b64decode(sec["public_key"][5:])
    assert len(raw_pub) == 1952

    revealed = client.get(f"/v1/apps/{app}/endpoints/{ep}/secret", headers=owner)
    assert revealed.status_code == 200
    versions = revealed.json()["data"]
    assert len(versions) == 2
    assert versions[0]["scheme"] == "v1"
    assert versions[0]["valid_until"] is not None
    assert versions[1]["scheme"] == "mldsa65"
    assert versions[1]["secret"] is None
    assert versions[1]["public_key"] == sec["public_key"]

    [db_row] = _sql(
        "SELECT scheme, length(public_key) AS pk_len FROM endpoint_secrets"
        " WHERE endpoint_id = $1 AND version = 2",
        ep,
    )
    assert (db_row["scheme"], db_row["pk_len"]) == ("mldsa65", 1952)
