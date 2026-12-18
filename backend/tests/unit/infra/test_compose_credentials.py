"""ADR-0032: only the postgres service may hold the bootstrap superuser's credentials."""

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
