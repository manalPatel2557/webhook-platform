# CLAUDE.md — rules for working in this repository

This is **webhook-platform**: a self-hostable, multi-tenant webhook delivery platform (FastAPI, PostgreSQL, custom asyncio workers). The full planning, requirements (RB-1.4) and design (DS-1.5) record is `docs/sdlc/SDLC-record.md`. Read the part you need before changing behaviour; the design is the source of truth.

**Start with `docs/PROJECT-CONTEXT.md`:** what to build now (V1.0), what not to build yet, what is done, and how the author works.

## How we work

- The author is learning the stack while building. Write code in **small blocks**, each with a short explanation of what it does and why, and the smallest amount of code that does the job.
- **Every block comes with a test.** The tests in design sections C.5.9 and C.6.4 say what "correct" means.
- Follow the milestone order in design C.11.4 (M1 → M7). Do not build ahead of the current milestone.
- Commit after each reviewed block, with a message naming the requirement or design IDs (for example `FR-DEL-13`, `DB-05`).
- Keep `LEARNING.md` up to date: files added, topics they use, questions still open.

## Architecture rules (enforced in CI by import-linter, `backend/pyproject.toml`)

- Closed layers: `api` / `worker` / `cli` → `services` → `domain` → `core`.
- `domain/` is pure Python: standard library and `core` only. No FastAPI, SQLAlchemy, HTTPX or cryptography.
- Services depend on the Protocols in `domain/ports.py`, never on `db/`, `security/` or `integrations/` directly. Entry points build the adapters and pass them in.
- Only `security/` imports `cryptography` or `argon2`; only `security/http_transport.py` makes outbound HTTP requests.
- All SQL lives in `db/repositories/`, with bound parameters only. Never build SQL with f-strings or `%`.

## Invariants never to break

- No database transaction or row lock is held during an HTTP request (FR-DEL-14).
- Every write after a claim is guarded by the fencing token (FR-DEL-05).
- Only `JobQueue.claim` moves a job to `in_flight`.
- The delivered body is the exact stored bytes; never re-serialise it (DB-07).
- Logs never contain secrets, API keys, tokens, URL userinfo or query strings (FR-OPS-07).
- The tenant context is set only in `UnitOfWork.begin()`, from the authenticated principal.

## Commands (run from `backend/`)

```
make check        # ruff, mypy, import-linter, tests with coverage (same as CI)
make test         # tests only
```
