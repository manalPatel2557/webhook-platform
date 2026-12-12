"""JSON log lines carry IDs and never secrets (NFR-OBS-02, FR-OPS-07, 5.9)."""

import asyncio
import io
import json
import logging
import logging.config
from collections.abc import Iterator
from pathlib import Path

import pytest

from webhooks.core.logging import bind, configure, handler, redact

BACKEND = Path(__file__).parents[2]


@pytest.mark.parametrize(
    ("text", "kept", "secret"),
    [
        ("POST https://x.io/h?token=abc failed", "https://x.io/h", "abc"),  # the 5.6 case
        (
            "https://ann:hunter2@hooks.example.com/in#frag",
            "https://hooks.example.com/in",
            "hunter2",
        ),
        ("Authorization: Bearer abc123", "Bearer [REDACTED]", "abc123"),
        ("secret whsec_MfKQ9r8GKYqrTwjUPD8ILPZIo2LaLaSw", "secret [REDACTED]", "whsec_MfKQ"),
        ("key whk_live_0123456789abcdef", "key [REDACTED]", "whk_live"),
    ],
)
def test_redact(text: str, kept: str, secret: str) -> None:
    assert kept in redact(text)
    assert secret not in redact(text)


@pytest.fixture
def lines() -> Iterator[io.StringIO]:
    stream = io.StringIO()
    out = handler(stream)
    root = logging.getLogger()
    level = root.level
    root.addHandler(out)
    root.setLevel(logging.INFO)
    yield stream
    root.removeHandler(out)
    root.setLevel(level)


def _read(stream: io.StringIO) -> list[dict[str, object]]:
    return [json.loads(line) for line in stream.getvalue().splitlines()]


def test_every_line_is_json_with_ids_and_no_secrets(lines: io.StringIO) -> None:
    log = logging.getLogger("webhooks.test")
    bind(request_id="req_1", tenant_id="ten_1", message_id=None)
    try:
        raise ConnectionError("https://x.io/h?token=abc refused")
    except ConnectionError:
        log.exception("Send to %s failed", "https://u:pw@x.io/h?token=abc", extra={"job_id": "j"})
    [line] = _read(lines)
    assert line["level"] == "error"
    assert (line["request_id"], line["tenant_id"], line["message_id"]) == ("req_1", "ten_1", None)
    assert line["job_id"] == "j"
    assert line["message"] == "Send to https://x.io/h failed"
    assert "ConnectionError" in str(line["error"])
    assert str(line["time"]).endswith("Z")
    raw = lines.getvalue()
    assert "abc" not in raw
    assert "pw" not in raw


async def test_ids_belong_to_the_task_that_bound_them(lines: io.StringIO) -> None:
    async def send(tenant: str) -> None:
        bind(tenant_id=tenant)
        await asyncio.sleep(0)
        logging.getLogger("webhooks.test").info("sent")

    await asyncio.gather(send("ten_a"), send("ten_b"))
    assert sorted(str(line["tenant_id"]) for line in _read(lines)) == ["ten_a", "ten_b"]


def test_uvicorn_log_config_and_worker_configure_use_json() -> None:
    root = logging.getLogger()
    saved = root.handlers[:], root.level
    try:
        config = json.loads((BACKEND / "config" / "logging.json").read_text())
        logging.config.dictConfig(config)
        [installed] = root.handlers
        assert installed.filters
        assert logging.getLogger("uvicorn.access").level == logging.WARNING
        stream = io.StringIO()
        configure(stream=stream)
        logging.getLogger("webhooks.test").info("hello")
        assert json.loads(stream.getvalue())["message"] == "hello"
    finally:
        root.handlers, root.level = saved[0], saved[1]
