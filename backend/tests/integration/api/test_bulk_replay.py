"""Bulk replay tasks through the API (FR-LOG-04). Single replay is in test_replay.py."""

from fastapi.testclient import TestClient

from .conftest import register_owner

URL = "https://hooks.example.com/billing"


def test_bulk_replay_creates_a_task(client: TestClient) -> None:
    owner, _ = register_owner(client)
    app = client.post("/v1/apps", json={"name": "Shop"}, headers=owner).json()["id"]
    endpoint = client.post(
        f"/v1/apps/{app}/endpoints", json={"url": URL, "filters": ["*"]}, headers=owner
    ).json()["id"]
    created = client.post(
        f"/v1/apps/{app}/endpoints/{endpoint}/replay",
        json={"since": "2026-01-01T00:00:00Z"},
        headers=owner,
    )
    assert created.status_code == 202, created.text
    task = created.json()
    assert (task["status"], task["statuses"], task["replayed"]) == (
        "pending",
        ["cancelled", "dead"],
        0,
    )
    assert client.get(created.headers["Location"], headers=owner).json()["id"] == task["id"]
    bad = client.post(
        f"/v1/apps/{app}/endpoints/{endpoint}/replay",
        json={"since": "2026-01-01T00:00:00Z", "statuses": ["succeeded"]},
        headers=owner,
    )
    assert bad.status_code == 422
    client.post(f"/v1/apps/{app}/endpoints/{endpoint}/disable", headers=owner)
    disabled = client.post(
        f"/v1/apps/{app}/endpoints/{endpoint}/replay",
        json={"since": "2026-01-01T00:00:00Z"},
        headers=owner,
    )
    assert disabled.status_code == 409


def test_bulk_replay_cross_tenant_404_and_viewer_403(client: TestClient) -> None:
    from .test_members import _join

    owner, _ = register_owner(client)
    app = client.post("/v1/apps", json={"name": "Shop"}, headers=owner).json()["id"]
    endpoint = client.post(
        f"/v1/apps/{app}/endpoints", json={"url": URL, "filters": ["*"]}, headers=owner
    ).json()["id"]

    other, _ = register_owner(client)
    assert (
        client.post(
            f"/v1/apps/{app}/endpoints/{endpoint}/replay",
            json={"since": "2026-01-01T00:00:00Z"},
            headers=other,
        ).status_code
        == 404
    )
    viewer, _ = _join(client, owner, "viewer")
    assert (
        client.post(
            f"/v1/apps/{app}/endpoints/{endpoint}/replay",
            json={"since": "2026-01-01T00:00:00Z"},
            headers=viewer,
        ).status_code
        == 403
    )
