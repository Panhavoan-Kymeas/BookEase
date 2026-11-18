# Testing

> **Status: DESIGN (proposed).** No tests exist yet. Update the coverage table at the bottom as
> tests are written; a feature is only "done" in PROJECT_CONTEXT.md when its tests pass.

## 1. Strategy

| Layer | What | Infrastructure |
|---|---|---|
| Unit | Pure logic: availability engine (interval math, slot generation, DST), status-transition table, slug/token helpers | none — fast, no DB |
| Integration (API) | Endpoints through `TestClient`: auth, tenant isolation, validation, business rules, pagination | **real PostgreSQL** + real Redis |
| Concurrency | Simultaneous bookings / payments using threads with separate DB connections | real PostgreSQL, committed data |
| Jobs | Celery task functions called directly; duplicate execution; retry/failure paths | real PostgreSQL; email backend replaced by an in-memory fake |
| Query behaviour | Query-count assertions on critical endpoints; `EXPLAIN` checks for key queries | real PostgreSQL |

SQLite is never used: exclusion constraints, `tstzrange`, partial indexes and `SKIP LOCKED` are
PostgreSQL-specific and are exactly what must be tested.

## 2. Mechanics

- **Test database:** `bookease_test` on the same PostgreSQL server (created by the DB init script).
  The schema is built once per session with `alembic upgrade head` — migrations are tested every run.
- **Isolation per test:** each test runs inside an outer transaction on a dedicated connection; the
  session uses `join_transaction_mode="create_savepoint"` so service-level `commit()` calls commit a
  SAVEPOINT; the outer transaction is rolled back at the end. Fast, no truncation.
- **Concurrency tests** need real commits visible across connections, so they use a separate fixture
  that commits and `TRUNCATE`s afterwards. Threads synchronize on a `threading.Barrier` so requests
  really overlap.
- **Redis:** dedicated logical DB (e.g. 15), flushed per test. "Redis unavailable" tests point the
  client at a closed port.
- **Time:** the code takes "now" from an injectable clock (`app/core/clock.py`); tests freeze it
  rather than patching `datetime` globally.
- **Factories:** small helper functions in `tests/factories.py` (no extra library unless it clearly
  pays off).
- **N+1 detection:** a fixture counts statements via SQLAlchemy's `before_cursor_execute` event;
  tests assert the count is constant when the number of returned rows grows (e.g. 2 vs 20
  appointments). Relationships use `lazy="raise"`, so unplanned lazy loads fail immediately.

## 3. Required scenarios (from the brief)

| Area | Scenario | Status |
|---|---|---|
| Auth | successful registration | ☐ |
| Auth | duplicate email registration | ☐ |
| Auth | successful login | ☐ |
| Auth | invalid credentials | ☐ |
| Auth | expired access token | ☐ |
| Auth | unauthorized request (no / malformed token) | ☐ |
| Auth | refresh rotation, reuse detection, logout revocation | ☐ |
| Tenancy | non-member cannot access a business | ☐ |
| Tenancy | STAFF cannot perform OWNER/ADMIN operations | ☐ |
| Tenancy | business data isolated (resource ids of another business → 404) | ☐ |
| Tenancy | cross-business appointment access rejected | ☐ |
| Booking | successful booking | ☐ |
| Booking | outside working hours | ☐ |
| Booking | during a break | ☐ |
| Booking | on a day off / holiday | ☐ |
| Booking | inactive service / inactive employee | ☐ |
| Booking | ineligible employee | ☐ |
| Booking | overlapping appointment rejected (incl. buffer) | ☐ |
| Booking | cancellation | ☐ |
| Booking | rescheduling | ☐ |
| Booking | automatic employee assignment | ☐ |
| Booking | duplicate idempotent request returns same appointment | ☐ |
| Booking | invalid status transitions | ☐ |
| Concurrency | N simultaneous bookings, same employee & overlapping slot → exactly 1 succeeds | ☐ |
| Concurrency | simultaneous auto-assign bookings → distinct employees | ☐ |
| Concurrency | concurrent duplicate idempotency key → one appointment | ☐ |
| Concurrency | concurrent payments for one appointment → one SUCCEEDED | ☐ |
| Performance | pagination (limits, totals, ordering) | ☐ |
| Performance | query count constant for appointment lists and availability | ☐ |
| Jobs | notification sent once under duplicate task execution; retry → FAILED after max attempts | ☐ |
| Caching | cache hit/miss, invalidation after updates, fail-open when Redis is down | ☐ |
| Rate limiting | 429 + `Retry-After` after limit | ☐ |

## 4. Running tests (available after Phase 1)

```bash
# inside Docker (recommended)
docker compose run --rm api pytest

# locally, against the Compose database/redis
cd backend && uv run pytest
uv run pytest tests/unit            # fast subset
uv run pytest -k concurrency -v     # concurrency tests
uv run pytest --cov=app             # coverage
```

Linting/type checks: `uv run ruff check . && uv run ruff format --check .`;
frontend: `pnpm lint && pnpm typecheck && pnpm build`.
