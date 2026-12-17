"""Custom endpoint headers through the API (FR-END-08): stored sealed, shown masked, validated.
The worker side (opened and sent) is in db/test_sealed_delivery.py."""

import pytest
from fastapi.testclient import TestClient

from .conftest import bearer, new_email, register
from .test_messages import Headers, _sql


@pytest.fixture
def owner(client: TestClient) -> Headers:
    body = register(client, new_email()).json()
    return bearer(body["session_token"], body["tenant"]["id"])


@pytest.fixture
def app_id(client: TestClient, owner: Headers) -> str:
    created = client.post("/v1/apps", json={"name": "Shop"}, headers=owner)
    app: str = created.json()["id"]
    return app


def test_custom_headers_are_sealed_and_shown_masked(
    client: TestClient, owner: Headers, app_id: str
) -> None:
    body = {
        "url": "https://hooks.example.com/h",
        "filters": ["*"],
        "headers": {"Authorization": "Bearer s3cret"},
    }
    created = client.post(f"/v1/apps/{app_id}/endpoints", json=body, headers=owner)
    assert created.status_code == 201, created.text
    endpoint = created.json()
    assert endpoint["headers"] == {"authorization": "********"}
    [row] = _sql("SELECT headers_ciphertext FROM endpoints WHERE id = $1", endpoint["id"])
    assert b"s3cret" not in bytes(row["headers_ciphertext"])

    path = f"/v1/apps/{app_id}/endpoints/{endpoint['id']}"
    assert client.patch(path, json={"url": body["url"]}, headers=owner).json()["headers"] == {
        "authorization": "********"
    }  # left out: kept
    assert client.patch(path, json={"headers": None}, headers=owner).json()["headers"] == {}
    [row] = _sql("SELECT headers_ciphertext FROM endpoints WHERE id = $1", endpoint["id"])
    assert row["headers_ciphertext"] is None


@pytest.mark.parametrize(
    "headers",
    [
        {"Content-Type": "text/plain"},
        {"webhook-signature": "x"},
        {"X-A": "1", "x-a": "2"},
        {"X-Bad": "line\r\nbreak"},
        {"Bad Name": "x"},
        {f"X-H{i}": "v" for i in range(21)},  # MAX_HEADERS is 20
    ],
)
def test_reserved_or_malformed_headers_are_refused(
    client: TestClient, owner: Headers, app_id: str, headers: dict[str, str]
) -> None:
    body = {"url": "https://hooks.example.com/h", "filters": ["*"], "headers": headers}
    response = client.post(f"/v1/apps/{app_id}/endpoints", json=body, headers=owner)
    assert response.status_code == 422
