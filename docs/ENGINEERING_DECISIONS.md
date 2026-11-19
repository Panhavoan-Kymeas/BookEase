# Engineering Decisions

Each decision records **context → decision → alternatives → trade-offs**. For the core backend
concepts required by the brief, each section also answers: *what problem it solves, where it is
implemented, how it works, why this approach, and its limitations.*

Status values: **Proposed** (agreed design, not yet built) · **Accepted** (implemented and tested) ·
**Superseded**. Update the status and the "Where" line when code lands.

---

## Part A — Platform decisions

### D1. Synchronous SQLAlchemy with psycopg 3 — *Accepted*
- **Context:** FastAPI supports both sync and async SQLAlchemy. Celery workers are synchronous and must
  share the same service layer.
- **Decision:** sync `Session` + `psycopg` (v3) driver. Route handlers are plain `def`, so FastAPI
  runs them in its thread pool.
- **Alternatives:** `AsyncSession` + `asyncpg`.
- **Why:** one code path for API and workers; simpler sessions, lazy-loading errors are explicit,
  simpler tests (including thread-based concurrency tests). The workload is DB-bound CRUD, where async
  brings little throughput benefit at this scale.
- **Trade-offs:** concurrency is bounded by the thread pool (default 40) and DB pool size, which must
  be sized together. Moving to async later would touch every repository function.

### D2. Feature-module backend layout — *Accepted*
Code is grouped by domain (`app/modules/appointments/…`), each module having `router.py` (HTTP),
`schemas.py` (Pydantic), `service.py` (business rules + transaction boundaries), `repository.py`
(queries, only where non-trivial) and `models.py` (ORM). Cross-cutting infrastructure lives in
`app/core/`. Chosen over a global layered layout (`routers/`, `services/`, …) because a feature is
then readable in one place. No generic repository base class (avoids needless abstraction).

### D3. Transaction ownership — *Accepted*
One session per request (FastAPI dependency). **Service functions own the transaction boundary**
(they call `commit()` at the end of a use case); the dependency rolls back on any exception.
Side-effects that must only happen if data was persisted (Celery enqueue, cache invalidation) run
**after** commit.

### D4. UUID primary keys, VARCHAR+CHECK enums, NUMERIC money — *Accepted*
See [DATABASE.md §1](DATABASE.md#1-conventions).

### D5. Public vs. management API split — *Accepted*
Unauthenticated read endpoints live under `/api/v1/public/businesses/...`; authenticated
management endpoints under `/api/v1/businesses/{business_id}/...`.
- **Why:** they differ in authentication, response shape (public views hide inactive records and
  internal fields), caching (only public responses are cached) and rate limiting. One path with
  caller-dependent representations would complicate all four.
- **Trade-off:** deviates from the example paths in the brief (`GET /businesses/{id}/availability`
  becomes `GET /public/businesses/{id}/availability`).

### D6. Token storage on the frontend — *Accepted*
Access token kept **in memory** only; refresh token in an `HttpOnly; Secure; SameSite=Strict` cookie
scoped to `/api/v1/auth`. The SPA is served same-origin (Vite proxy in dev), so the cookie works
without CORS credentials.
- **Why:** an XSS bug cannot read the refresh token; `SameSite=Strict` + path scoping makes CSRF on
  the refresh endpoint ineffective (it only returns a token to same-origin JS).
- **Alternative:** both tokens in `localStorage` — simpler but exposes long-lived credentials to XSS.
- **Implementation:** `frontend/src/auth/tokenStore.ts`, `frontend/src/api/client.ts` (one retry
  after a **single-flight** refresh: concurrent 401s share one refresh call, which matters because
  refresh tokens rotate), `frontend/src/auth/AuthProvider.tsx` (restores the session on load).
- **Known limitation:** two *browser tabs* refreshing at the same moment can race — the slower tab
  presents an already-rotated token, which reuse detection treats as theft, logging the user out.
  Acceptable for this project; a short grace period for the immediately-previous token would fix it.

### D7. Development email backend — *Accepted*
`EMAIL_BACKEND=console|smtp`. Docker Compose includes **Mailpit** (`axllent/mailpit`, SMTP catcher
with a web UI on :8025) so notifications can be inspected during demos. Production would only change
the SMTP settings.
- **Alternative considered:** MailHog — functionally equivalent but unmaintained since 2020; Mailpit
  is its maintained drop-in successor (same ports).
- **Trade-off:** one extra dev-only container. The `console` backend needs nothing.

### D8. Dependency management — *Accepted*
- Backend: **uv** — exact versions (`==`) in `pyproject.toml` *and* a committed, hashed `uv.lock`.
  Runtime and dev dependencies are separate groups. Add with `uv add --bounds exact <pkg>`.
- Frontend: **pnpm** — exact versions in `package.json` (`pnpm add -E`), committed
  `pnpm-lock.yaml`, `packageManager` field pins the pnpm version. pnpm's default
  `minimumReleaseAge` (packages must have been public for a while before install) is kept as a
  supply-chain safeguard; when a just-released version is rejected, pin the previous release
  instead of adding an exclusion.
- Docker images: `python:3.13-slim`, `ghcr.io/astral-sh/uv:0.12.8`, `node:22-alpine`,
  `postgres:17-alpine`, `redis:7.4-alpine`, `axllent/mailpit:v1.34.0`.
- SQLAlchemy is on the **2.1** line, which keeps the 2.0-style API required by the brief.
- Upgrades are deliberate: one change updating the lockfile + running the full test suite.

### D9. Frontend libraries — *Accepted*
React + TypeScript + Vite + React Router + TanStack Query + Tailwind CSS (as required). Additional,
each with a concrete reason:
- `react-hook-form` + `zod` — form state and client-side validation with typed schemas.
- `openapi-typescript` (dev) — generates TS types from the FastAPI OpenAPI schema so API types are
  never hand-duplicated.
- No date library: times are rendered in the **business** timezone with the built-in
  `Intl.DateTimeFormat` (`src/lib/time.ts`, including a DST-safe local-midnight helper). The
  originally planned `date-fns` / `date-fns-tz` turned out unnecessary and were not added.
- `vitest` + `jsdom` + `@testing-library/react` + `@testing-library/dom` (dev, Phase 7) — the
  frontend had no automated tests. Vitest runs on the existing Vite config (same plugins and
  module resolution as the app, no separate Babel/Jest setup); Testing Library tests components
  the way a user sees them (roles and text, not internals); jsdom provides the DOM.
- No component library: a handful of small Tailwind components in `src/components/ui/`.

### D10. No PostgreSQL Row-Level Security — *Accepted*
Tenant isolation is enforced by (a) membership dependencies on every business route, (b) every query
filtering by `business_id`, (c) composite foreign keys preventing cross-tenant references.
RLS would add defense in depth but complicates pooled connections (per-request `SET` of tenant
context) and migrations. Revisit if the project grows.

---

## Part B — Core backend concepts

### Redis caching — *Accepted, implemented* (`app/core/cache.py`; availability, public profile, public services)
1. **Problem:** public business pages, service lists and availability are read far more often than
   they change; availability is the most expensive computation in the system.
2. **Where:** `app/core/cache.py` (helpers), used by `businesses`, `service_catalog`, `availability` services.
3. **How:** cache-aside — read Redis; on miss compute from PostgreSQL and `SET key value EX ttl`.
   | Data | Key | TTL |
   |---|---|---|
   | Public business profile | `biz:{id}:public` | 10 min |
   | Active services | `biz:{id}:services` | 10 min |
   | Availability | `avail:{biz}:v{ver}:{service}:{employee or any}:{from}:{days}` | 60 s |
4. **Why:** simplest pattern; the DB stays the source of truth; short TTLs bound staleness.
5. **Trade-offs:** availability may be up to 60 s stale *for display only* — booking always
   re-validates against the database and the exclusion constraint, so stale cache can never cause a
   double booking, only a `409` the UI handles by refreshing slots.

**Redis unavailable:** cache calls are wrapped; connection errors are logged at `WARNING` and treated
as a miss (fail-open). Short socket timeouts keep the request from hanging.

### Cache invalidation — *Accepted; availability version implemented*
- Profile/services: **as implemented**, these keys (`pub:{biz}:v{ver}:profile|services`, 10 min)
  embed the same per-business version as availability instead of using explicit `DEL`s — one
  invalidation mechanism, at the cost of also dropping them on bookings (cheap to recompute).
  The services endpoint still checks the business status live, so a deactivated business 404s
  immediately.
- Availability: **version key** `avail:{biz}:ver` incremented (`INCR`) after any appointment,
  schedule, exception, employee or service change in that business. The version is part of every
  availability key, so all cached availability of the business is invalidated in O(1) without `SCAN`;
  orphaned keys expire by TTL.
- Invalidation happens after commit so another request cannot re-cache pre-commit data.
  Implemented by registering the business id on the session (`cache.invalidate_availability`)
  and bumping in a SQLAlchemy `after_commit` listener; `after_rollback` discards it, so failed
  changes bump nothing. Call sites: employee create/update/services, weekly hours/breaks,
  exceptions, service create/update, business update, every appointment write.
- `CACHE_ENABLED=false` disables caching (test suite default, except `test_cache.py`).

### Rate limiting — *Accepted, implemented* (`app/core/rate_limit.py`)
1. **Problem:** credential stuffing on login, spam registrations, scraping of availability, booking abuse.
2. **Where:** `app/core/rate_limit.py`, applied as route dependencies (register, availability) or
   called in the handler where the subject comes from the body/user (login, booking).
   `X-Forwarded-For` is only honoured when the direct peer is in `TRUSTED_PROXIES` (last hop
   taken), so clients cannot spoof their way around per-IP limits. `RATE_LIMIT_ENABLED=false`
   disables it (used by the test suite, except `test_rate_limit.py`).
3. **How:** fixed-window counter: `INCR key` + `EXPIRE key window` in one pipeline/Lua call; key =
   `rl:{name}:{subject}:{window_start}`. Exceeded → `429` with `Retry-After`.
   | Endpoint | Subject | Limit |
   |---|---|---|
   | login | IP + email; IP | 5/min; 20/min |
   | register | IP | 10/hour |
   | public availability | IP | 60/min |
   | booking | user | 10/min |
4. **Why:** fixed windows are simple, O(1) memory per key and good enough for abuse protection.
5. **Trade-offs:** burst of up to 2× the limit at window edges (sliding-window would fix this at more
   cost). On Redis failure the limiter **fails open** (availability over protection) and logs —
   documented risk for login. Client IP is taken from `X-Forwarded-For` only when the request comes
   from a configured trusted proxy.

### Database indexing — *Proposed*
1. **Problem:** dashboard, history and availability queries filter appointments by business,
   employee, customer and time range.
2. **Where:** model `__table_args__` + Alembic migrations; justification table in
   [DATABASE.md](DATABASE.md).
3. **How:** composite B-tree indexes whose leading column is the equality filter and second column
   the range/sort column (`(business_id, start_at)` etc.); the GiST exclusion index doubles as the
   employee time-range index; partial indexes for job queues.
4. **Why:** each index maps to a named query; nothing is indexed "just in case".
5. **Trade-offs:** every index slows writes slightly. Candidate indexes are verified with
   `EXPLAIN (ANALYZE, BUFFERS)` on seeded data in Phase 5, and the plans are recorded below.

*EXPLAIN ANALYZE findings:* none yet.

### Query optimization & N+1 prevention — *Proposed*
1. **Problem:** lists (appointments with employee/service/customer names) can issue one query per row.
2. **Where:** repositories of each module.
3. **How:** `selectinload`/`joinedload` chosen per query (`joinedload` for many-to-one, `selectinload`
   for collections); availability loads all inputs in a fixed number of set-based queries; reports use
   SQL aggregation (`GROUP BY`, `date_trunc` in the business timezone) instead of Python loops.
   Relationships default to `lazy="raise"` so accidental lazy loads fail loudly in tests.
4. **Why:** `lazy="raise"` turns N+1 from a silent performance bug into a test failure.
5. **Trade-offs:** every query must declare what it loads (slightly more verbose).
   Tests assert query counts on critical endpoints (see TESTING.md).

### Transactions — *Proposed*
Multi-row changes (booking, rescheduling, status change, payment, refund, invitation acceptance,
business creation) run in **one transaction**, owned by the service function (D3). Row locks
(`SELECT … FOR UPDATE`) serialize competing changes to the same appointment or payment. Isolation
stays at `READ COMMITTED`; correctness for overlapping bookings comes from the exclusion constraint,
not from isolation level.

### Concurrency control (double-booking prevention) — *Proposed*
1. **Problem:** "check availability, then insert" has a race window: two requests both see the slot
   free and both insert.
2. **Where:** `appointments_no_overlap` exclusion constraint (migration) + error mapping in
   `app/modules/appointments/service.py`.
3. **How:** see [DATABASE.md — The overlap constraint](DATABASE.md#the-overlap-constraint-core-integrity-guarantee).
   The second concurrent insert blocks on the index entry until the first commits, then fails with
   `23P01` → `409`. Auto-assignment retries the next candidate in a SAVEPOINT.
4. **Why:** the guarantee lives in the database, so it holds for every code path (API, workers,
   future admin scripts) and every isolation level.
5. **Alternatives considered:** `SELECT … FOR UPDATE` on the employee row (serializes all bookings
   for an employee, needs discipline in every code path); `SERIALIZABLE` isolation (requires retry
   loops, harder to reason about); advisory locks (application-level, easy to forget).
   **Limitation:** the constraint protects appointment-vs-appointment overlap only. Schedule rules
   (working hours) are validated in application code; a concurrent schedule edit could race with a
   booking. Mitigation: booking takes `FOR SHARE` on the employee row and schedule edits take
   `FOR UPDATE`, serializing the two.

### Idempotency — *Accepted, implemented* (`app/modules/idempotency/`)
1. **Problem:** client retries (timeouts, double clicks) of `POST /appointments` must not create
   duplicate bookings.
2. **Where:** `app/modules/idempotency/`, used by appointment creation (and payment creation).
3. **How:**
   - Client sends `Idempotency-Key` (UUID recommended, ≤ 255 chars). Required on `POST /appointments`.
   - **Scope:** `(user_id, scope, key)` — keys from different users never collide.
   - Inside the booking transaction, `INSERT` the idempotency record first. A concurrent duplicate
     blocks on the unique index until the first transaction finishes; it then sees the committed
     record and **replays** the stored status code and body (header `Idempotent-Replayed: true`).
   - Same key with a different request hash → `422 IDEMPOTENCY_KEY_REUSED`.
   - If the original request failed (transaction rolled back), no record exists and the retry is
     processed normally.
   - **Expiry:** 24 h (`expires_at`); hourly Celery cleanup deletes expired rows.
4. **Why:** storing the record in the *same* transaction as the appointment makes "appointment
   created" and "key consumed" atomic — no half states.
5. **Implementation notes:** `response_status`/`response_body` are nullable because the row is
   inserted before the result exists; they are filled before the same commit, so other
   transactions never see a pending row. An expired row with the same key is deleted and the key
   reused. The frontend derives one key per distinct booking choice (service, employee, slot,
   note), so double clicks and retries reuse it while a changed request gets a new one.
6. **Trade-offs:** only successful (committed) responses are replayed; 4xx business errors are
   recomputed on retry (they may legitimately change, e.g. the slot was freed).

### Background jobs — *Accepted, implemented*
1. **Problem:** email delivery is slow and unreliable and must not block or fail API requests;
   reminders and cleanup need scheduling.
2. **Where:** `app/worker/celery_app.py` (app + beat schedule), `tasks.py` in each module.
3. **How:** Celery with Redis broker; `celery-beat` container for periodic tasks; `acks_late=True`,
   `task_reject_on_worker_lost=True`. Tasks receive **ids**, never ORM objects, and re-read state
   from the DB. Notification retries are scheduled in the outbox row (`scheduled_for` backoff),
   not with Celery countdowns.
   | Task | Trigger |
   |---|---|
   | `notifications.send(id)` | after commit (SQLAlchemy `after_commit` hook) |
   | `notifications.dispatch_pending` | every 1 min (sweeper / outbox relay / retries) |
   | `appointments.queue_reminders` | every 5 min |
   | `appointments.expire_stale_pending` | every 5 min |
   | `idempotency.cleanup_expired` | hourly |
   | `auth.cleanup_refresh_tokens` | daily (expired tokens only; revoked-unexpired kept for reuse detection) |
4. **Why:** duplicate execution is made harmless by DB-level guards (`SKIP LOCKED` claims, status
   predicates, unique `dedupe_key`) rather than by trusting the broker's delivery semantics.
5. **Trade-offs:** Redis as broker is simpler than RabbitMQ but less durable; the DB outbox + sweeper
   compensates for lost messages. Email delivery is at-least-once.

### Logging and error handling — *Proposed*
- Stdlib `logging` with a JSON formatter (no extra dependency); `request_id` (from `X-Request-ID` or
  generated) stored in a `contextvar` and added to every log line and error response.
- Request log: method, path template, status, duration, user id — never bodies, tokens, or passwords.
- Business events logged at `INFO` (`appointment.created`, `payment.failed`, …).
- `AppError` hierarchy (`NotFound`, `Forbidden`, `Conflict`, `BusinessRuleViolation`, …) mapped by
  central exception handlers to the standard error envelope (see API.md). Unhandled exceptions →
  `500 INTERNAL_ERROR` with no internal details; full traceback only in server logs.

---

## Part C — Smaller decisions recorded during implementation

- **Argon2id via `argon2-cffi`** (library defaults, RFC 9106 low-memory profile); hashes are
  upgraded transparently on login when parameters change (`check_needs_rehash`). Login verifies
  against a dummy hash when the email is unknown so timing does not reveal registered emails.
- **Opaque refresh tokens, not JWTs:** they must be revocable and are looked up in the DB anyway;
  stored as SHA-256 (fast hashing is fine for 256-bit random values, unlike passwords).
- **Roles are never embedded in the JWT** — `require_role` reads `business_members` per request
  (one indexed query) so demotion/removal is effective immediately (tested).
- **403 vs 404 for businesses:** non-members get `403` for an existing business (businesses are
  public anyway); resources *inside* a business (members, later employees, appointments) from
  another tenant return `404`.
- **Last-owner rule** is enforced with `SELECT … FOR UPDATE` on the business row, serializing
  concurrent membership changes so two owners cannot demote each other simultaneously.
- **Slugs:** ASCII-folded from the name; on collision a random 6-hex suffix is appended, with a
  retry if a concurrent insert wins the unique constraint.
- **Comma-separated list settings** (`CORS_ORIGINS`, `TRUSTED_PROXIES`) instead of JSON for
  readable `.env` files.
- **Invitation tokens are shown once** (like API keys): only the SHA-256 hash is stored; until
  email delivery exists (Phase 5) the API returns the token to the inviter at creation time.
- **Schedule edits lock the employee row** (`SELECT … FOR UPDATE`), and so does service
  assignment; booking will take `FOR SHARE` on the same row (Phase 4) so schedule changes and
  booking validation are serialized per employee.
- **Whole-set replacement (`PUT`) for weekly hours, breaks and service assignments** instead of
  per-row CRUD: the UI edits a week at a time, validation (overlaps) needs the whole set anyway,
  and one transaction keeps it consistent.
- **Test factories commit** (= release a SAVEPOINT under the per-test transaction) so code under
  test that rolls back after an expected `IntegrityError` doesn't discard the test's setup data.
- **Availability engine is pure** (`availability/engine.py`: no I/O, UTC instants, half-open
  intervals) and shared by the availability endpoint and booking validation; data is loaded in a
  fixed number of queries independent of the number of employees/days.
- **Booking validates the schedule but leaves conflicts to the database**: the exclusion constraint
  decides; auto-assignment tries candidates (fewest appointments that day first) each inside a
  SAVEPOINT. Employee rows are locked `FOR SHARE` while validating so a concurrent schedule edit
  (`FOR UPDATE`) cannot slip in between.
- **Response relationships use `lazy="raise"`** on `Appointment`: every list must eager-load
  explicitly, so an accidental N+1 fails in tests instead of silently running.
