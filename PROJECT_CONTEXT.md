# BookEase — Project Context

> **Start here.** This is the central, always-current description of the project: what it is, how it
> is built, and exactly what state it is in. Detailed documents live in [`docs/`](docs/).
>
> **Current state (2026-11-18): Phase 4 (appointments) complete.** Customers can find a business,
> pick a service, employee (or "any") and a free slot, and book; they can view, cancel and
> reschedule their appointments. Businesses see and manage appointments (confirm, complete,
> no-show, cancel) and customers. Double booking is prevented by a PostgreSQL exclusion constraint,
> verified with real concurrent transactions. **Phase 5 (engineering) complete:** idempotency keys,
> rate limiting, Redis caching, email notifications (outbox + Celery + Mailpit) and index
> verification with EXPLAIN ANALYZE on 584k appointments. **Phase 6 complete:** simulated
> payments and refunds, reports, dashboard overview/calendar, walk-in customers and staff booking.
> Next: Phase 7 (hardening and polish) — see §10.

## Documentation map

| Document | Contents |
|---|---|
| [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md) | Original project brief (verbatim) |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Containers, backend/frontend structure, module rules, request lifecycle |
| [docs/DATABASE.md](docs/DATABASE.md) | Every table and column, constraints, indexes with justification, overlap constraint |
| [docs/API.md](docs/API.md) | API conventions, error format, endpoint catalogue |
| [docs/BUSINESS_LOGIC.md](docs/BUSINESS_LOGIC.md) | Roles/permissions, schedules, availability, booking, transitions, payments, notifications |
| [docs/ENGINEERING_DECISIONS.md](docs/ENGINEERING_DECISIONS.md) | Decisions with alternatives & trade-offs (caching, rate limiting, concurrency, idempotency, jobs …) |
| [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) | Environment variables, Docker, migrations, local setup |
| [docs/TESTING.md](docs/TESTING.md) | Test strategy, infrastructure, required-scenario checklist |
| [docs/SECURITY.md](docs/SECURITY.md) | Security review: controls, where enforced, tests, accepted risks |

---

## 1. Project overview

**BookEase** is a multi-tenant appointment booking platform. Businesses (salons, barbershops,
clinics, trainers, consultants, tutors) manage employees, services, working schedules, customers and
appointments; customers discover businesses and book appointments — either with a chosen employee or
with automatic assignment of any eligible, free employee.

It is a portfolio project whose focus is backend engineering quality: correct business rules,
database-enforced integrity (no double booking, even under concurrency), tenant isolation, caching,
rate limiting, idempotency, background jobs and documentation.

**User types:** anonymous visitors (browse), customers (any registered user), and business members
with roles **OWNER**, **ADMIN**, **STAFF**. One account can be a customer and a member of several
businesses at once.

**Main functionality:** authentication · business & membership management · employees & invitations
· services · schedules (weekly hours, breaks, days off, holidays, custom hours) · availability
calculation · booking / cancellation / rescheduling with status lifecycle · customer records ·
email notifications & reminders · simulated payments & refunds · business dashboard & reports.

## 2. Technology stack

| Technology | Why |
|---|---|
| Python 3.13, **FastAPI** | typed request validation, dependency injection for auth/tenancy, automatic OpenAPI docs |
| **SQLAlchemy 2.0** (sync) + **psycopg 3** | typed ORM + explicit SQL control; sync so API and Celery share one service layer (decision D1) |
| **Alembic** | versioned, reviewed, reversible schema migrations |
| **Pydantic v2** / pydantic-settings | request/response schemas; configuration from environment |
| **PostgreSQL 17** | exclusion constraints (`btree_gist`, `tstzrange`) for double-booking prevention, partial indexes, `SKIP LOCKED` |
| **Redis 7.4** | cache-aside caching, rate-limit counters, Celery broker |
| **Celery** (+ beat) | notification delivery, reminders, scheduled processing, cleanup |
| **PyJWT**, **argon2-cffi** | JWT access tokens; Argon2id password hashing |
| **Pytest** | unit, integration (real PostgreSQL), concurrency tests |
| **React + TypeScript + Vite** | SPA frontend |
| **React Router**, **TanStack Query** | routing; server-state caching/invalidation |
| **Tailwind CSS** | styling without a heavy component library |
| react-hook-form + zod, openapi-typescript, date-fns(-tz) | forms/validation, generated API types, timezone-aware dates (D9) |
| **Docker Compose** | one-command local environment (db, redis, api, worker, beat, frontend, Mailpit) |
| uv / pnpm lockfiles | pinned, reproducible dependencies (D8) |

## 3. Architecture

```
React SPA ──/api/v1──▶ FastAPI ──▶ PostgreSQL (source of truth)
                          │  └────▶ Redis (cache, rate limits)
                          └─enqueue─▶ Redis broker ──▶ Celery worker ──▶ PostgreSQL, email
                                                  Celery beat ─┘ (periodic tasks)
```

- **Backend:** feature modules under `backend/app/modules/<domain>/` with `router.py` (HTTP) →
  `service.py` (business rules, transactions) → `repository.py` (queries) → `models.py` (ORM);
  `schemas.py` for Pydantic. Infrastructure in `app/core/` (config, db, security, cache, rate limit,
  errors, logging). Services own transaction boundaries; side-effects (task enqueue, cache
  invalidation) run after commit.
- **Request lifecycle:** request-id middleware → Pydantic validation → dependencies (DB session,
  current user, business membership/role, rate limit) → service → response schema; central handlers
  convert errors to one envelope; one structured log line per request.
- **Frontend:** `src/api/` (fetch client with token refresh + generated types), `src/features/*`
  (TanStack Query hooks + pages per feature), `src/components/ui/` (shared components).
- **Background jobs:** outbox pattern — notification rows are written in the business transaction,
  delivered by Celery tasks that claim rows with `FOR UPDATE SKIP LOCKED`; beat runs a sweeper,
  reminders, stale-PENDING expiry and cleanups.

Details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## 4. Database design

15 required tables plus `refresh_tokens` and `business_invitations`. Full columns, constraints and
index justifications: [docs/DATABASE.md](docs/DATABASE.md).

```mermaid
erDiagram
    USERS ||--o{ REFRESH_TOKENS : owns
    USERS ||--o{ BUSINESS_MEMBERS : "member of"
    BUSINESSES ||--o{ BUSINESS_MEMBERS : has
    BUSINESSES ||--o{ BUSINESS_INVITATIONS : issues
    BUSINESSES ||--o{ EMPLOYEES : employs
    USERS |o--o{ EMPLOYEES : "linked account"
    BUSINESSES ||--o{ SERVICES : offers
    EMPLOYEES ||--o{ EMPLOYEE_SERVICES : provides
    SERVICES ||--o{ EMPLOYEE_SERVICES : "provided by"
    EMPLOYEES ||--o{ EMPLOYEE_WORKING_HOURS : works
    EMPLOYEES ||--o{ EMPLOYEE_BREAKS : takes
    BUSINESSES ||--o{ AVAILABILITY_EXCEPTIONS : "holidays"
    EMPLOYEES |o--o{ AVAILABILITY_EXCEPTIONS : "days off / custom hours"
    BUSINESSES ||--o{ CUSTOMERS : "has records of"
    USERS |o--o{ CUSTOMERS : "linked account"
    BUSINESSES ||--o{ APPOINTMENTS : hosts
    EMPLOYEES ||--o{ APPOINTMENTS : performs
    SERVICES ||--o{ APPOINTMENTS : "booked as"
    CUSTOMERS ||--o{ APPOINTMENTS : books
    APPOINTMENTS ||--o{ APPOINTMENT_EVENTS : "audit trail"
    APPOINTMENTS ||--o{ PAYMENTS : "paid by"
    APPOINTMENTS |o--o{ NOTIFICATIONS : triggers
    USERS ||--o{ IDEMPOTENCY_RECORDS : sends

    USERS {
        uuid id PK
        string email UK
        string password_hash
    }
    BUSINESSES {
        uuid id PK
        string slug UK
        string timezone
        string status
    }
    BUSINESS_MEMBERS {
        uuid business_id FK
        uuid user_id FK
        string role
    }
    EMPLOYEES {
        uuid id PK
        uuid business_id FK
        uuid user_id FK
        bool is_active
    }
    SERVICES {
        uuid id PK
        uuid business_id FK
        int duration_minutes
        int buffer_minutes
        numeric price
    }
    EMPLOYEE_SERVICES {
        uuid employee_id PK
        uuid service_id PK
        uuid business_id FK
    }
    EMPLOYEE_WORKING_HOURS {
        uuid employee_id FK
        int weekday
        time start_time
        time end_time
    }
    EMPLOYEE_BREAKS {
        uuid employee_id FK
        int weekday
        time start_time
        time end_time
    }
    AVAILABILITY_EXCEPTIONS {
        uuid business_id FK
        uuid employee_id FK
        string kind
        date start_date
        date end_date
    }
    CUSTOMERS {
        uuid id PK
        uuid business_id FK
        uuid user_id FK
        string email
    }
    APPOINTMENTS {
        uuid id PK
        uuid business_id FK
        uuid employee_id FK
        uuid service_id FK
        uuid customer_id FK
        timestamptz start_at
        timestamptz end_at
        timestamptz blocked_until
        string status
        numeric price
    }
    APPOINTMENT_EVENTS {
        uuid appointment_id FK
        string event_type
        jsonb data
    }
    PAYMENTS {
        uuid id PK
        uuid appointment_id FK
        numeric amount
        string status
    }
    NOTIFICATIONS {
        uuid id PK
        string dedupe_key UK
        string status
        int attempts
    }
    IDEMPOTENCY_RECORDS {
        uuid user_id FK
        string scope
        string key
        string request_hash
    }
```

**Key design decisions**
- **No double booking, enforced by PostgreSQL:** `EXCLUDE USING gist (employee_id WITH =,
  tstzrange(start_at, blocked_until, '[)') WITH &&) WHERE status IN ('PENDING','CONFIRMED')`.
  Concurrent conflicting inserts/updates are serialized by the index; the loser gets `23P01` → HTTP 409.
- **Tenant integrity:** composite FKs `(x_id, business_id)` make cross-business references impossible.
- **Time:** instants as UTC `timestamptz`; schedules as local `time` + business IANA timezone.
- **Money:** `NUMERIC(10,2)`; appointment price/currency are snapshots.
- **History preserved:** appointments/payments use `ON DELETE RESTRICT`; entities are deactivated, not deleted.

## 5. Authentication and authorization

- **Registration/login:** email + password; Argon2id hashes. Login returns a 15-minute **JWT access
  token** (HS256; `sub`, `exp`, `iat`, `jti`, `type`) and sets a 14-day **opaque refresh token** as
  an HttpOnly, `SameSite=Strict` cookie scoped to `/api/v1/auth`.
- **Refresh:** token is looked up by SHA-256 hash; each use **rotates** it. Presenting an already
  rotated token is treated as theft → the whole token family is revoked.
- **Logout:** revokes the refresh-token family and clears the cookie. Access tokens are short-lived
  and not individually revocable (documented trade-off).
- **Roles are not stored in the JWT:** membership/role is read from `business_members` per request,
  so role changes take effect immediately.
- **Tenant isolation:** every business route depends on `require_member(business_id, min_role)`;
  every query filters by `business_id`; resources of other tenants return 404; composite FKs back
  this up in the database. Customers only see appointments linked to their own user.
- Permission matrix: [docs/BUSINESS_LOGIC.md §1](docs/BUSINESS_LOGIC.md#1-actors-and-roles).

## 6. Business logic (summary)

| Flow | Essentials (full detail in [BUSINESS_LOGIC.md](docs/BUSINESS_LOGIC.md)) |
|---|---|
| Business registration | one transaction: business + OWNER membership; timezone validated |
| Employee creation | bookable employee record (account optional); invitations link accounts via hashed tokens |
| Service creation | duration, buffer (after service), price, active flag; employees assigned via composite-FK join table |
| Availability | fixed number of bulk queries → pure interval engine: hours (or custom hours) − breaks − exceptions − busy appointments → slots aligned to the slot interval within notice/advance window |
| Booking | idempotency check → validate service/employee/schedule against fresh DB state → insert; exclusion constraint is the final arbiter → 409 on conflict |
| Auto-assignment | eligible + scheduled candidates ordered by daily load; each tried in a SAVEPOINT until one insert succeeds |
| Cancellation | row lock → transition check → cancel → refund if paid → event + notification |
| Rescheduling | in-place update re-validated like a booking; constraint re-checks the new range |
| Payments | simulated card tokens; appointment row locked; partial unique index prevents double charge |
| Notifications | outbox row in the same transaction → Celery task claims with `SKIP LOCKED` → retries → `SENT`/`FAILED`; dedupe keys make reminders idempotent |

## 7. Engineering decisions (summary)

| Concept | Approach | Where (planned) |
|---|---|---|
| Redis caching | cache-aside; public profile & services (10 min), availability (60 s); fail-open | `app/core/cache.py` |
| Cache invalidation | `DEL` after commit; per-business **version key** for availability | `app/core/cache.py` |
| Rate limiting | Redis fixed-window counters; 429 + `Retry-After`; fail-open | `app/core/rate_limit.py` |
| Indexing | composite B-tree per named query + GiST exclusion index + partial job indexes; verified with `EXPLAIN ANALYZE` | migrations, DATABASE.md |
| Query optimization / N+1 | explicit eager loading, `lazy="raise"`, set-based availability loading, SQL aggregation for reports; query-count tests | repositories |
| Transactions | service-owned, one per use case, `FOR UPDATE` on contended rows | services |
| Concurrency control | exclusion constraint + SAVEPOINT retries; `FOR SHARE`/`FOR UPDATE` between booking and schedule edits | appointments module |
| Idempotency | `(user, scope, key)` record inserted in the booking transaction; replay or 422 on mismatch; 24 h expiry | `app/modules/idempotency/` |
| Background jobs | Celery + beat; DB guards make duplicate execution harmless | `app/worker/`, `*/tasks.py` |

Rationale, alternatives and trade-offs: [docs/ENGINEERING_DECISIONS.md](docs/ENGINEERING_DECISIONS.md).

## 8. Codebase navigation

```
BookEase/
├── PROJECT_CONTEXT.md            # this file
├── CLAUDE.md                     # working rules for AI-assisted development sessions
├── README.md
├── docker-compose.yml            # dev stack: db, redis, api, worker, beat, frontend, mailpit
├── .env.example                  # every configuration variable (copy to .env)
├── infra/postgres/init/          # creates the test database on first DB start
├── docs/                         # detailed documentation (see map above)
├── backend/
│   ├── pyproject.toml, uv.lock   # pinned dependencies, ruff + pytest config
│   ├── Dockerfile                # one image for api / worker / beat
│   ├── alembic.ini, alembic/     # migrations (env.py reads DATABASE_URL from settings)
│   ├── app/
│   │   ├── main.py               # create_app(): middleware, exception handlers, routers
│   │   ├── core/                 # config, database (Base, get_db), redis, logging, errors, middleware
│   │   ├── api/                  # v1 router aggregation, health, deps.py (current user, require_role)
│   │   ├── modules/              # auth, users, businesses (+ invitations), employees, service_catalog, schedules,
│   │   │                         #   availability (pure engine + loader), customers, appointments
│   │   ├── db/models.py          # imports all models for Alembic metadata
│   │   └── worker/celery_app.py  # Celery app, reliability settings, beat schedule
│   └── tests/                    # conftest (PostgreSQL fixtures), factories, helpers, unit/, integration/
└── frontend/
    ├── package.json, pnpm-lock.yaml, vite.config.ts (dev proxy /api), tsconfig.json, eslint.config.js
    └── src/
        ├── main.tsx, router.tsx  # providers and route tree
        ├── api/                  # client (auth + refresh), errors, generated schema.d.ts, types, per-resource modules
        ├── auth/                 # tokenStore, AuthContext/useAuth, AuthProvider, RequireAuth guard
        ├── lib/                  # query client defaults, query keys, form helpers
        ├── components/           # ui/ (fields, Button, Card, Pagination, states…), layout/
        ├── features/             # account/, discovery/, dashboard/ (hooks, staffHooks, pages, editors), system/
        └── pages/                # generic pages (404, route error, status)
```

Target layout for the remaining modules: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## 9. API overview

Base `/api/v1`, JSON, Bearer JWT, `{items,total,limit,offset}` pagination, unified error envelope
`{"error":{code,message,details,request_id}}`, money as decimal strings, UTC ISO timestamps.

| Group | Main endpoints | Auth |
|---|---|---|
| Auth | `POST /auth/register` `/login` `/refresh` `/logout` | public (rate-limited) / cookie |
| Profile | `GET/PATCH /users/me`, `GET /users/me/businesses` | user |
| Public | `GET /public/businesses[/{id}[/services\|/employees\|/availability]]` | none (cached) |
| Businesses | `POST /businesses`, `GET/PATCH /businesses/{id}`, members, invitations | member roles |
| Staff & catalog | `/businesses/{id}/employees`, `/services`, `/working-hours`, `/breaks`, `/availability-exceptions` | ADMIN (STAFF: own schedule) |
| Appointments | `POST/GET /appointments`, `GET /appointments/{id}`, `PATCH …/cancel` `/reschedule` `/status`, `GET /businesses/{id}/appointments` | customer / member |
| Customers | `/businesses/{id}/customers` | STAFF+ |
| Payments | `POST/GET /payments`, `POST /payments/{id}/refund`, `GET /businesses/{id}/payments` | customer / ADMIN |
| Reports | `/businesses/{id}/reports/summary`, `/revenue` | ADMIN+ |

Full catalogue: [docs/API.md](docs/API.md).

## 10. Implementation plan and status

Legend: ☐ pending · ◐ partial · ☑ done (implementation **and** tests complete).

| Phase | Scope | Exit criteria | Status |
|---|---|---|---|
| 0 Design | requirements review, architecture, DB/API design, docs skeleton | design approved | ☑ |
| 1 Foundation | repo structure; FastAPI app factory, config, logging, error envelope, health checks; SQLAlchemy + Alembic (btree_gist migration); React/Vite/Tailwind/Router/Query shell; Docker Compose (db, redis, api, worker, beat, frontend, mailpit); pytest infrastructure on PostgreSQL; ruff/eslint | `docker compose up` works; `/health/ready` green; pytest + lint pass | ☑ |
| 2 Auth & tenancy | users, register/login/refresh/logout, profile; businesses, memberships, RBAC deps, tenant isolation; public business discovery; frontend auth + business creation | auth & tenancy tests in TESTING.md pass | ☑ |
| 3 Business management | employees, invitations, services, assignments, working hours, breaks, exceptions; dashboard pages for these | CRUD + permission tests pass | ☑ |
| 4 Appointments | availability engine + endpoint, booking (specific/auto), exclusion constraint, transitions, cancel, reschedule, history, customers; booking wizard + customer pages | booking + concurrency tests pass | ☑ |
| 5 Engineering | idempotency, Redis caching + invalidation, rate limiting, Celery notifications/reminders/cleanup, index verification with EXPLAIN ANALYZE, N+1 tests | related tests pass; EXPLAIN findings documented | ☑ |
| 6 Payments & dashboard | simulated payments/refunds, reports, dashboard overview/calendar, staff booking on behalf, customer search | tests pass; dashboard usable | ☑ |
| 7 Refinement | security review, performance investigation, test gaps, docs review, seed data | all checklists green | ☐ |

### Completed
- ☑ Requirements captured (`docs/REQUIREMENTS.md`)
- ☑ Design documentation (all `docs/*.md`)
- ☑ **Phase 6 payments & dashboard:** simulated payments done — `tok_success`/`tok_decline`,
  amount from the price snapshot, appointment row lock + partial unique index against double
  charging (concurrency-tested), `402 CARD_DECLINED` with the failed attempt recorded, optional
  idempotency key, ADMIN refunds, automatic refund on cancellation, payment history (mine /
  business), `paid` flag on appointments; migration `0008`. Reports: summary (by status, per-employee
  utilization from the schedule engine) and revenue (gross/refunds/net per day/week/month in the
  business timezone). Walk-in customers and
  staff booking on behalf (always CONFIRMED, no minimum notice, STAFF own calendar only).
  Frontend: dashboard overview (today's agenda; for ADMIN+ next-7-days counts and per-employee
  utilization, 30-day simulated revenue), week calendar in the business timezone, "New booking"
  panel (find or create a walk-in customer, service, employee, slot), payments page with refunds,
  and a clearly labelled simulated pay panel on "My appointments". Verified end to end against the
  running stack through the dev proxy.
- ☑ **Phase 5 engineering:** idempotency for `POST /appointments` done (record in the same
  transaction, replay, key-reuse detection, per-user scope, 24 h expiry with hourly Celery cleanup,
  frontend sends a key per booking choice; migration `0005`; incl. concurrent double-submit test);
  Redis fixed-window rate limiting on login/register/availability/booking (fails open, trusted-proxy
  aware); Redis cache for public availability with per-business version invalidated after commit.
  Public profile and services are cached under the same version. Computed effective-schedule
  endpoint (working/busy/free per day) for staff. Notifications: transactional outbox
  (`notifications`, migration `0006`) for booking/confirmation/cancellation/reschedule/reminder/
  invitation emails, after-commit enqueue, `SKIP LOCKED` delivery, backoff retries via the
  per-minute sweeper, reminders, stale-PENDING expiry, refresh-token and idempotency cleanup jobs;
  verified end to end with the worker and Mailpit.
  Index verification: `backend/scripts/explain_indexes.sql` on 584k appointments — busy-interval
  query rewritten to use the GiST exclusion index for the time range (11.5 → 0.4 ms), customer
  search index added (migration `0007`), plan regression tests.
- ☑ **Phase 4 appointments:** pure timezone/DST-aware availability engine + public endpoint;
  booking for a specific employee or automatic assignment (load-balanced, SAVEPOINT retry);
  exclusion constraint `appointments_no_overlap`; status transitions; cancellation (customer notice
  window); in-place rescheduling; audit events; my/business appointment lists; business-scoped
  customers (search, notes, history). Frontend: booking wizard (`/b/:id/book`), My appointments
  (cancel, reschedule with slot picker), dashboard Appointments (filters, actions) and Customers
  (search, notes). Migration `0004`; unit, integration and real-concurrency tests.
- ☑ **Phase 3 business management:** employees (optional account link, deactivation),
  services (NUMERIC price, duration, buffer, active flag, unique name per business), service
  assignments (whole-set replace, composite-FK tenant guarantee), weekly working hours and breaks
  (whole-week replace, overlap validation, STAFF may edit only their own), availability exceptions
  (UNAVAILABLE full/partial day, CUSTOM_HOURS, business-wide closures), invitations (hashed
  one-time token, 7-day expiry, role rules, accept links/creates employee); public services and
  employees endpoints; dashboard pages for employees & schedules, services, holidays, invitations,
  and an accept-invitation page. Migration `0003`.
- ☑ **Phase 2 auth & tenancy:** registration (normalized email, Argon2id), login with uniform
  failure responses, 15-min JWT access tokens, rotating opaque refresh tokens in an HttpOnly
  SameSite=Strict cookie with reuse detection (family revocation), logout, profile + password
  change (revokes sessions); businesses with settings and slug generation; memberships with
  `require_role` RBAC dependency (roles read per request), last-owner protection under row lock;
  public discovery with search/city filter/pagination; frontend auth provider (in-memory token,
  single-flight refresh), login/register/account pages, discovery + public profile, dashboard with
  overview/settings/members. Migration `0002`.
- ☑ **Phase 1 foundation:** Compose stack (7 services, health-checked DB/Redis); settings with
  secret validation; JSON logging with request ids; error envelope + last-resort 500 handler that
  never leaks internals; `/health` and `/health/ready`; SQLAlchemy engine/session/Base with naming
  convention; Alembic with migration `0001` (`btree_gist`); Celery worker + beat with reliability
  settings; pytest on real PostgreSQL (migrations-built schema, per-test rollback, model/migration
  drift check, downgrade/upgrade round trip); React/Vite/Tailwind/Router/TanStack Query shell with
  API client, error normalization and a live system-status widget.
- Test suite: **221 backend tests passing** (`docker compose run --rm api pytest`).

### Partially completed
- ◐ **Phase 7 refinement:** staff availability without minimum notice
  (`GET /businesses/{id}/availability`, used by "New booking") done. Security review done
  ([docs/SECURITY.md](docs/SECURITY.md)): security headers, 1 MB body limit, docs hidden and HSTS
  in production, exact CORS lists, three unbounded inputs fixed; `test_security.py`. Demo seed data
  (`backend/scripts/seed_demo.py`, `--reset`, refuses production) done. Route-level code splitting:
  entry bundle 563 → 349 kB (110 kB gzip); dashboard, booking, account and form libraries load on
  first visit, with a progress bar while a page downloads.

### Pending
- Phase 7 (security review, frontend tests, demo seed data, README/docs polish).

### Known bugs
- (none known)

### Open issues
- (none)

### Missing tests
- Frontend has no automated tests yet (typecheck, lint and build only; flows verified manually
  against the API). Remaining backend scenarios are listed in
  [docs/TESTING.md](docs/TESTING.md#3-required-scenarios-from-the-brief).

### Technical debt
- Starlette deprecates `httpx` for its TestClient in favour of `httpx2`; the switch was deferred
  until that package's provenance is verified (tests currently emit one deprecation warning).
- Docker images are development images (dev dependencies, `--reload`); no production image yet.
- Concurrent refresh from two browser tabs can trip reuse detection and log the user out
  (see ENGINEERING_DECISIONS.md D6).
- No frontend automated tests yet (only typecheck/lint/build); backend tests cover the API.

### Decisions confirmed by the project owner (2026-11-18)
- D1 sync SQLAlchemy · D5 `/public/...` prefix for unauthenticated reads · booking requires an
  account · STAFF can view all business appointments/customers · D7 Mailpit for dev email.

## 11. Running the project

Full details: [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).

1. Prerequisites: Docker + Compose v2 (optional: Python 3.13 + uv, Node ≥ 22.22 + pnpm 11).
2. `cp .env.example .env`, set `SECRET_KEY` and `POSTGRES_PASSWORD` (also in the two DB URLs).
3. `docker compose up --build` — the API applies migrations on start.
4. Frontend http://localhost:5173 · API docs http://localhost:8001/docs · Mailpit http://localhost:8025.
5. Tests: `docker compose run --rm api pytest` ([docs/TESTING.md](docs/TESTING.md)).

## 12. Important notes

**Assumptions** (full list in [BUSINESS_LOGIC.md §14](docs/BUSINESS_LOGIC.md#14-assumptions-to-revisit-if-requirements-change)):
booking requires an account · no overnight shifts · buffer applies after a service · one appointment
per employee at a time · single currency per business · businesses are deactivated, not deleted.

**Conventions future development must respect**
1. The exclusion constraint is the source of truth for overlap — never replace it with app-only checks.
2. Every business-scoped query filters by `business_id`; new business-owned tables carry `business_id`
   and use composite FKs when referencing other business-owned rows.
3. Store instants in UTC; convert with the business timezone only at schedule/presentation boundaries.
4. Services own transactions; enqueue tasks and invalidate caches only after commit.
5. Booking never trusts cached availability.
6. Schema changes only via reviewed Alembic migrations, with DATABASE.md and the ER diagram updated
   (Mermaid below + `scripts/diagrams/build.sh erd` for `docs/diagrams/erd.drawio.png`).
7. Docs are updated in the same task as the code; nothing is marked done without passing tests.

**Known limitations:** fixed-window rate limiting allows edge bursts; rate limiting and caching fail
open when Redis is down; email delivery is at-least-once; access tokens are valid until expiry after
logout.
