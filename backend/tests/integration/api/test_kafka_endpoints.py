"""Kafka destination endpoint creation API tests (FR-DST-01)."""

import pytest
from fastapi.testclient import TestClient

from .conftest import register_owner
from .test_messages import _sql


@pytest.fixture
def kafka_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("WEBHOOK_KAFKA_DESTINATIONS", "true")


def test_kafka_endpoints_are_refused_unless_the_operator_enables_them(
    client: TestClient,
) -> None:
    owner, _ = register_owner(client)
    app = client.post("/v1/apps", json={"name": "Events"}, headers=owner).json()["id"]
    resp = client.post(
        f"/v1/apps/{app}/endpoints",
        json={
            "kind": "kafka",
            "filters": ["*"],
            "kafka": {"brokers": ["kafka.example.com:9092"], "topic": "events"},
        },
        headers=owner,
    )
    assert resp.status_code == 422
    assert "kafka_disabled" in resp.text


def test_create_kafka_endpoint_validates_broker_ssrf_and_seals_credentials(
    kafka_on: None, client: TestClient
) -> None:
    owner, _ = register_owner(client)
    app = client.post("/v1/apps", json={"name": "Events"}, headers=owner).json()["id"]

    blocked = client.post(
        f"/v1/apps/{app}/endpoints",
        json={
            "kind": "kafka",
            "filters": ["*"],
            "kafka": {
                "brokers": ["127.0.0.1:9092"],
                "topic": "events",
                "sasl_username": "svc",
                "sasl_password": "secret_kafka_password",
            },
        },
        headers=owner,
    )
    assert blocked.status_code == 422

    created = client.post(
        f"/v1/apps/{app}/endpoints",
        json={
            "kind": "kafka",
            "filters": ["*"],
            "kafka": {
                "brokers": ["kafka.example.com:9092"],
                "topic": "events",
                "sasl_username": "svc",
                "sasl_password": "secret_kafka_password",
                "tls": True,
            },
        },
        headers=owner,
    )
    assert created.status_code == 201, created.text
    ep = created.json()
    assert ep["kind"] == "kafka"
    assert "secret_kafka_password" not in created.text

    [row] = _sql("SELECT kind, destination_ciphertext FROM endpoints WHERE id = $1", ep["id"])
    assert row["kind"] == "kafka"
    assert b"secret_kafka_password" not in bytes(row["destination_ciphertext"])
