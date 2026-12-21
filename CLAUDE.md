# CLAUDE.md — rules for working in this repository

This is **webhook-platform**: a self-hostable, multi-tenant webhook delivery platform (FastAPI, PostgreSQL, custom asyncio workers, Next.js dashboard). The planning, requirements (**RB-1.6**) and design (**DS-1.5**) record, with every accepted change request (CR-01 to CR-24), is `docs/sdlc/SDLC-record.md`. The design is the source of truth; requirements change only through a change request (SDLC B.16).

**Scope now:** V1 is tagged `v1.1.0`; every V2 sprint (S0 to S10) is built. V2 verification continues in `docs/V2-IMPLEMENTATION-TRACKER.md`. CR-28 (22 December 2026) opens the production readiness programme: work only on the blocks scheduled in `docs/SPRINT-PLAN.md`; anything else needs a change request.

## Starting a session (read selectively, never whole large files)

1. This file, then `HANDOFF.local.md` if it exists: current state and the next action.
2. Name the task, then read only the source files and doc sections it touches.
3. Do **not** read at startup: `docs/PROJECT-CONTEXT.md`, `docs/sdlc/SDLC-record.md` (~80k tokens), `LEARNING.md`, the whole git log or the whole tree. Look things up when the task needs them:
   - Requirement text: `grep -n "^| FR-XXX-NN |" docs/sdlc/SDLC-record.md`, then read that row.
   - Design section: index with `grep -n "^#### C\." docs/sdlc/SDLC-record.md`, then read that line range. Acceptance criteria: B.12; tests: C.5.9 (database), C.6.4 (state machines); milestones C.11.4; V2 sprints C.11.5.
   - Scope, settled decisions, what is done: `docs/PROJECT-CONTEXT.md`, by section (its top lists them).
   - `LEARNING.md` is the author's study file: read it only for a study session, topic explanation, interview prep, or to add a block's entry (append to the section you need, located with `grep -n "^## "`).

## How we work

- The author is learning the stack while building. Write code in **small blocks**, each with a short explanation of what it does and why, and the smallest amount of code that does the job.
- **Every block comes with a test.** The tests in design sections C.5.9 and C.6.4 say what "correct" means.
- Commit and push only when the user says so; one commit per reviewed block, naming the requirement or design IDs (for example `FR-DEL-13`, `DB-05`). Keep the repo SHA-1 (`git rev-parse --show-object-format`).
- After a block: add its files, topics and open questions to `LEARNING.md`, and its state to `docs/PROJECT-CONTEXT.md` §4.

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
- The tenant context is set only in `UnitOfWork.begin()`, from the authenticated principal; every tenant table has RLS.
- Endpoint URLs pass the SSRF checks on save and at every attempt (FR-END-02); 3xx responses are never followed (FR-DEL-09). Signing secrets are stored with envelope encryption (FR-SEC-01).

## Commands (run from `backend/`)

```
make check        # ruff, mypy, import-linter, tests with coverage (same as CI)
make test         # tests only
```
