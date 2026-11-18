# Testing

> **Status:** infrastructure implemented (Phase 1). The scenario table in §3 tracks coverage; a
> feature is only "done" in PROJECT_CONTEXT.md when its tests pass.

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
- **Time:** code calls `clock.now()` (`app/core/clock.py`); tests `monkeypatch` that function
  rather than patching `datetime` globally.
- **Password hashing:** an autouse fixture swaps in minimal Argon2 parameters so tests stay fast.
- **Factories:** `tests/factories.py` inserts users/businesses/memberships directly and builds
  `auth_headers(user)` from a real signed token.
- **N+1 detection:** a fixture counts statements via SQLAlchemy's `before_cursor_execute` event;
  tests assert the count is constant when the number of returned rows grows (e.g. 2 vs 20
  appointments). Relationships use `lazy="raise"`, so unplanned lazy loads fail immediately.

## 3. Required scenarios (from the brief)

| Area | Scenario | Status / test |
|---|---|---|
| Auth | successful registration | ☑ `test_auth.py::test_register_success` |
| Auth | duplicate email registration | ☑ `test_register_duplicate_email_is_case_insensitive` |
| Auth | successful login | ☑ `test_login_success_sets_http_only_refresh_cookie` |
| Auth | invalid credentials | ☑ `test_login_invalid_credentials_are_indistinguishable` |
| Auth | expired access token | ☑ `test_expired_token_is_unauthorized` |
| Auth | unauthorized request (no / malformed token) | ☑ `test_missing_token…, test_malformed_token…` |
| Auth | refresh rotation, reuse detection, logout revocation | ☑ `test_refresh_rotates_token, test_refresh_token_reuse_revokes_whole_family, test_logout_revokes_refresh_token` |
| Tenancy | non-member cannot access a business | ☑ `test_businesses.py::test_view_business_requires_membership` |
| Tenancy | STAFF cannot perform OWNER/ADMIN operations | ☑ `test_update_settings_requires_admin, test_only_owner_changes_roles, test_members_list_requires_admin` |
| Tenancy | business data isolated (resource ids of another business → 404) | ☑ `test_employee_of_other_business_is_404, test_service_of_other_business_is_404, test_member_ids_are_scoped_to_business, test_database_rejects_cross_tenant_assignment` |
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
| Concurrency | N simultaneous bookings, same employee & overlapping slot → exactly 1 succeeds | ☑ `test_concurrent_bookings_for_same_employee_exactly_one_wins` |
| Concurrency | simultaneous auto-assign bookings → distinct employees | ☑ `test_concurrent_auto_assignment_uses_each_free_employee_once` |
| Concurrency | concurrent duplicate idempotency key → one appointment | ☑ `test_concurrent_duplicate_idempotency_key_creates_one_appointment` |
| Concurrency | concurrent payments for one appointment → one SUCCEEDED | ☑ `test_concurrent_payments_for_one_appointment_charge_once` |
| Performance | pagination (limits, totals, ordering) | ☑ `test_public_listing_pagination (more per list endpoint later)` |
| Performance | query count constant for list endpoints | ☑ employees, availability, my appointments (`*_query_count_is_constant`) |
| Jobs | notification sent once under duplicate task execution; retry → FAILED after max attempts | ☐ |
| Caching | cache hit/miss, invalidation after updates, fail-open when Redis is down | ☐ |
| Rate limiting | 429 + `Retry-After` after limit | ☐ |

### Additional coverage so far
- Error envelope, request ids, no leakage of internals or submitted values (`test_error_handling.py`)
- Health/readiness incl. DB and Redis outages (`test_health.py`)
- Migrations: at head, `btree_gist` installed, models == migrations, downgrade/upgrade (`test_migrations.py`)
- Settings validation, JSON log formatting (`tests/unit/`)
- Tenant scoping of member ids, role change effective immediately, last-owner protection,
  public listing hides inactive businesses and settings, LIKE-wildcard escaping (`test_businesses.py`)
- Profile update, password change revokes sessions (`test_users.py`)

- Phase 3: service validation/uniqueness/visibility, employee linking rules, service assignment
  replacement, weekly schedule validation (overlap, overnight, weekday, seconds), staff may edit
  only their own schedule, exceptions validation/permissions/listing, invitation lifecycle
  (accept, single-use, email match, role rules, revoke, expiry, re-invite).
- **Query counting:** fixture `count_queries` (conftest) counts statements via
  `before_cursor_execute`; tests assert the count does not grow with the number of rows.

- Phase 4: availability engine unit tests (breaks, buffers, busy time, exceptions, custom hours,
  timezone, DST gap and offset change, booking window); availability endpoint; booking (specific,
  auto-assign, double booking, buffer, validation codes, booking window, eligibility); the
  exclusion constraint directly (bypassing application checks); visibility per role; status
  transitions incl. staff-own rule; cancellation notice; reschedule incl. self-overlap and events;
  business-scoped customers. **Concurrency** (`test_booking_concurrency.py`): threads with their
  own connections and real commits, synchronized by a barrier; data is truncated afterwards.
- Test JWTs are always issued with the real clock (PyJWT validates `iat`/`exp` against real time),
  so tests may freeze `clock.now` for business rules.

- Phase 5: idempotency (replay, reuse with a different body, per-user scope, failed request
  doesn't consume the key, required header, expiry/cleanup, concurrent double submit); rate
  limiting against real Redis with an isolated key prefix (per IP+email, per IP, `Retry-After`,
  fail-open on Redis errors, spoofed `X-Forwarded-For` ignored); availability cache (hit avoids
  schedule queries, invalidation by schedule change and booking, rollback doesn't bump, fail-open); public profile
  and services caching (zero queries on hit, invalidated by business/service updates);
  notifications (rows written with each change and not on failure, enqueue only after commit,
  dedupe, delivery once, backoff then FAILED with sanitized error, sweeper grace, invitation token
  scrubbed after sending, idempotent reminders incl. after reschedule, stale-PENDING expiry,
  `SKIP LOCKED` with two real connections); refresh-token cleanup keeps revoked-unexpired rows.
- Staff booking (`test_staff_booking.py`): walk-in creation and duplicate email, always CONFIRMED,
  STAFF limited to own calendar, minimum notice skipped but past rejected, idempotent replay,
  walk-in linked to the account on later online booking.
- Reports: counts and utilization against a known schedule; revenue buckets in a UTC+7
  business (a 23:30 UTC payment lands on the next local day), refunds by refund date, monthly roll-up.
- **Query plans** (`test_query_plans.py`): with sequential scans disabled, the busy-interval query
  must use the GiST exclusion index with the range in the index condition, and customer search the
  `(business_id, full_name)` index — regression guards for the EXPLAIN ANALYZE findings.
- Tests set `NOTIFICATIONS_DISPATCH_ENABLED=false` and call `deliver()` with a fake sender; the
  real worker → Mailpit path was verified manually.

## 4. Running tests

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
