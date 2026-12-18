"""Who holds which credential: the bootstrap superuser (ADR-0032) and mTLS keys (ADR-0029)."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[4]
# the files live outside backend/: present in a repo checkout (CI), absent in a backend-only copy
pytestmark = pytest.mark.skipif(
    not (ROOT / "docker-compose.yml").is_file(), reason="needs the repository checkout"
)


@pytest.mark.parametrize("name", ["docker-compose.yml", "docker-compose.split.yml"])
def test_bootstrap_credentials_stay_in_the_postgres_service(name: str) -> None:
    lines = [line.split("#")[0] for line in (ROOT / name).read_text().splitlines()]
    start = lines.index("  postgres:")
    end = next(i for i in range(start + 1, len(lines)) if re.match(r"  \w", lines[i]))
    elsewhere = "\n".join(lines[:start] + lines[end:])
    assert "POSTGRES_USER: webhook_bootstrap" in "\n".join(lines[start:end])
    for secret in ("POSTGRES_PASSWORD", "POSTGRES_USER", "webhook_bootstrap"):
        assert secret not in elsewhere


@pytest.mark.parametrize("name", ["docker-compose.yml", "docker-compose.split.yml"])
def test_kafka_controller_listens_on_loopback(name: str) -> None:
    # Kafka 3.9 exits at start-up when this listener is on 0.0.0.0: the workers then fall back to
    # polling PostgreSQL, so nothing else shows that the broker is down
    assert "CONTROLLER://127.0.0.1:29093" in (ROOT / name).read_text()


def test_each_split_service_mounts_only_its_own_key() -> None:
    text = (ROOT / "docker-compose.split.yml").read_text()
    body = text[text.index("\nservices:\n") : text.index("\nsecrets:\n")]
    blocks = re.split(r"\n  (?=[a-z])", body)[1:]
    mounts = {b.split(":")[0]: re.findall(r"(pki_\w+):/", b) for b in blocks}
    issued = mounts.pop("certs")
    assert len(issued) == len(set(issued)) == 11
    assert "pki_ca" not in [v for volumes in mounts.values() for v in volumes]
    shared = {"partitions": "pki_migrate", "dashboard-mtls": "pki_dashboard", "dashboard": None}
    for service, volumes in mounts.items():
        own = shared.get(service, "pki_" + service.replace("-", "_"))
        assert volumes == ([own] if own else []), service
