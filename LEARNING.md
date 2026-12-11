# LEARNING.md — study checklist

The projects are built first and studied afterwards. For each topic: learn it, answer about 15 questions (easy, medium, hard), then explain and rewrite the files that use it. Paste this file at the start of each study session so the next step is clear.

**Question formats:** MCQ, multiple select, predict the output, find the bug, spot the vulnerability, fill in the blank, code completion, ordering, matching, true/false with a reason, trace the state, explain this file, write a block from a spec, design trade-off.

## Topics

| # | Topic | Used by | Learned | Questions | Score |
| --- | --- | --- | --- | --- | --- |
| 1 | Python basics: types, functions, modules, packages | everything | ☐ | ☐ | |
| 2 | Python: dataclasses, enums, type hints, `Protocol` | `domain/` | ☐ | ☐ | |
| 3 | Python: exceptions and custom errors | `core/errors.py`, `domain/` | ☐ | ☐ | |
| 4 | Dates and times: `datetime`, time zones, HTTP dates | `domain/retry_policy.py` | ☐ | ☐ | |
| 5 | Regular expressions | `domain/subscriptions.py` | ☐ | ☐ | |
| 6 | pytest: tests, fixtures, parametrize | `tests/` | ☐ | ☐ | |
| 7 | Tooling: venv, pyproject, ruff, mypy, import-linter | `backend/pyproject.toml` | ☐ | ☐ | |
| 8 | Git and GitHub Actions CI | `.github/workflows/ci.yml` | ☐ | ☐ | |
| 9 | Docker and Docker Compose | `docker-compose.yml` | ☐ | ☐ | |
| 10 | Architecture: layers, ports and adapters, dependency rule | whole repo | ☐ | ☐ | |
| 11 | Webhooks: retries, backoff, jitter, `Retry-After`, state machines | `domain/` | ☐ | ☐ | |

More topics are added as milestones M2–M7 add files (SQL, PostgreSQL locking and RLS, asyncio, FastAPI, HTTPX, cryptography, SSRF).

## Files to explain

| File | What it does | Topics | Explained | Rewritten |
| --- | --- | --- | --- | --- |
| `backend/pyproject.toml` | Dependencies, lint, types, tests, import contracts | 7, 10 | ☐ | ☐ |
| `backend/src/webhooks/core/errors.py` | Base error types | 3 | ☐ | ☐ |
| `backend/src/webhooks/core/clock.py` | Injectable clock for tests | 2, 4 | ☐ | ☐ |
| `backend/src/webhooks/domain/delivery_state.py` | Job states and allowed transitions (DR-09) | 2, 11 | ☐ | ☐ |
| `backend/src/webhooks/domain/retry_classes.py` | Failure → retry class (FR-DEL-13) | 2, 11 | ☐ | ☐ |
| `backend/src/webhooks/domain/retry_policy.py` | Schedules, jitter, Retry-After (FR-DEL-03, 12) | 4, 11 | ☐ | ☐ |
| `backend/src/webhooks/domain/subscriptions.py` | Event-type filters (FR-END-03) | 5 | ☐ | ☐ |

## Weak spots

(Filled in after each question set: questions answered wrong, to revisit.)
