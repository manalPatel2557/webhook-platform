"""docker-compose.supabase.yml (ADR-0039, CR-30, C.5.4).

Least-privilege roles, the session pooler and verified TLS.
"""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[4]
FILE = ROOT / "docker-compose.supabase.yml"
pytestmark = pytest.mark.skipif(not FILE.is_file(), reason="needs the repository checkout")

URL = re.compile(r"WEBHOOK_(\w+)_DATABASE_URL: (.+)$", re.MULTILINE)


def _urls() -> list[tuple[str, str]]:
    return URL.findall(FILE.read_text())


def test_every_process_uses_its_own_role_through_the_session_pooler() -> None:
    urls = _urls()
    assert {kind for kind, _ in urls} == {"OWNER", "APP", "WORKER"}
    for kind, url in urls:
        role = {"OWNER": "webhook_owner", "APP": "webhook_app", "WORKER": "webhook_worker"}[kind]
        assert url.startswith(f"postgresql+asyncpg://{role}.${{SUPABASE_PROJECT_REF")
        # 6543 is the transaction pooler: it breaks the worker's session advisory lock
        assert ":5432/" in url
        assert "6543" not in url
        assert url.endswith("?ssl=verify-full")


def test_no_supabase_admin_credentials_in_the_stack() -> None:
    text = "\n".join(line.split("#")[0] for line in FILE.read_text().splitlines())
    for secret in ("postgres.", "service_role", "SUPABASE_SERVICE", "POSTGRES_PASSWORD"):
        assert secret not in text


@pytest.mark.parametrize("service", ["postgres", "backup", "restore-check"])
def test_local_database_services_do_not_start(service: str) -> None:
    lines = FILE.read_text().splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith(f"  {service}:"))
    assert lines[start + 1].strip() == 'profiles: ["local-db"]'
