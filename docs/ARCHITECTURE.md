# Architecture

> **Status:** the container setup, `app/core/`, `app/api/` and the frontend shell exist (Phase 1).
> Domain modules are added phase by phase; the trees below show the target layout and are updated
> as modules land.

## 1. System overview

```mermaid
flowchart LR
    Browser["React SPA<br/>(Vite, TanStack Query)"] -->|"/api/v1 (same origin via proxy)"| API["FastAPI app<br/>(uvicorn)"]
    API --> PG[("PostgreSQL 17<br/>source of truth")]
    API --> R[("Redis 7.4<br/>cache · rate limits · broker")]
    API -- "enqueue task (after commit)" --> R
    R --> W["Celery worker"]
    B["Celery beat<br/>(periodic tasks)"] --> R
    W --> PG
    W --> M["Email backend<br/>(console / Mailpit SMTP)"]
```

| Container | Role |
|---|---|
| `api` | FastAPI application served by uvicorn; runs Alembic migrations on start in dev |
| `worker` | Celery worker — notifications, reminders, cleanup |
| `beat` | Celery beat — schedules periodic tasks |
| `db` | PostgreSQL |
| `redis` | Redis (DB 0 cache + rate limits, DB 1 Celery broker/results) |
| `frontend` | Vite dev server; proxies `/api` to `api` |
| `mailpit` | Dev SMTP catcher with web UI (dev only) |

## 2. Backend

### 2.1 Directory layout (target)

```
backend/
├── pyproject.toml / uv.lock     # dependencies (pinned via lockfile)
├── alembic.ini
├── alembic/versions/            # migrations (reviewed by hand)
├── Dockerfile
├── app/
│   ├── main.py                  # app factory: middleware, routers, exception handlers
│   ├── core/                    # cross-cutting infrastructure (no business rules)
│   │   ├── config.py            # pydantic-settings; all config from env vars
│   │   ├── database.py          # engine, session factory, get_db dependency, naming convention
│   │   ├── security.py          # Argon2 hashing, JWT encode/decode, token hashing
│   │   ├── redis.py             # Redis client(s)
│   │   ├── cache.py             # cache-aside helpers, version keys, fail-open wrappers
│   │   ├── rate_limit.py        # RateLimit dependency
│   │   ├── errors.py            # AppError hierarchy + exception handlers
│   │   ├── logging.py           # JSON formatter, request-id contextvar
│   │   ├── middleware.py        # request id + request logging
│   │   └── pagination.py        # Page[T] schema, limit/offset params, sort whitelist helper
│   ├── api/
│   │   ├── deps.py              # get_current_user, require_member(roles), common dependencies
│   │   └── v1.py                # includes all module routers under /api/v1
│   ├── modules/                 # one package per domain
│   │   ├── auth/                # register, login, refresh, logout; RefreshToken model
│   │   ├── users/               # profile
│   │   ├── businesses/          # Business, BusinessMember, BusinessInvitation; public + mgmt routes
│   │   ├── employees/           # Employee, EmployeeService
│   │   ├── service_catalog/     # Service (named to avoid clashing with "service layer")
│   │   ├── schedules/           # working hours, breaks, availability exceptions
│   │   ├── availability/        # engine.py (pure interval math) + service.py (data loading, cache)
│   │   ├── customers/
│   │   ├── appointments/        # Appointment, AppointmentEvent, booking, transitions
│   │   ├── payments/
│   │   ├── notifications/       # Notification model, email backends, Celery tasks
│   │   ├── idempotency/
│   │   └── reports/             # dashboard statistics and revenue (read-only SQL aggregation)
│   ├── db/models.py             # imports every model so Alembic sees the full metadata
│   └── worker/celery_app.py     # Celery app + beat schedule
└── tests/
    ├── conftest.py              # DB, client, factories, auth helpers
    ├── unit/                    # pure logic (availability engine, transitions, DST)
    └── integration/             # API + PostgreSQL + Redis
```

### 2.2 Inside a module

| File | Responsibility | May depend on |
|---|---|---|
| `router.py` | HTTP only: parse/validate input, auth dependencies, call service, return schema | schemas, service, `api/deps` |
| `schemas.py` | Pydantic request/response models | — |
| `service.py` | Business rules, authorization beyond membership, transaction boundaries, post-commit side-effects | repository, models, other modules' services |
| `repository.py` | SQLAlchemy queries (only when non-trivial) | models |
| `models.py` | ORM mappings and table-level constraints | `core/database` |
| `tasks.py` | Celery tasks (thin wrappers calling service functions) | service |

Rules: routers never touch the session directly beyond passing it on; services never import FastAPI
(`Request`, `HTTPException`) — they raise `AppError`s; modules talk to each other via service
functions, not via each other's routers.

### 2.3 Request lifecycle

1. **Middleware:** assign/propagate `X-Request-ID` → start timer.
2. **Routing + validation:** FastAPI validates path/query/body with Pydantic (`422` on failure).
3. **Dependencies:** `get_db` (session) → `get_current_user` (JWT, optional for public routes) →
   `require_member(business_id, roles)` (tenant + role check) → rate limiter where configured.
4. **Service:** business rules, queries, transaction, commit, post-commit side-effects.
5. **Response:** serialized through the response schema (never ORM objects directly).
6. **Errors:** any `AppError` → standard envelope with its status; validation errors → `422`
   envelope; anything else → logged with traceback, `500` without details.
7. **Middleware:** log one structured line (method, route, status, duration, user id, request id).

### 2.4 Background job architecture
- API services write `notifications` rows inside the business transaction (outbox), then enqueue
  `send_notification(id)` after commit.
- Worker tasks open their own session, claim rows with `FOR UPDATE SKIP LOCKED`, and are safe to
  run twice. Beat schedules sweepers, reminders, stale-PENDING expiry and cleanups.
- Details and rationale: [ENGINEERING_DECISIONS.md — Background jobs](ENGINEERING_DECISIONS.md#background-jobs--proposed).

## 3. Frontend

### 3.1 Directory layout (target)

```
frontend/
├── package.json / pnpm-lock.yaml
├── vite.config.ts               # dev proxy /api → backend
├── src/
│   ├── main.tsx                 # QueryClientProvider, AuthProvider, RouterProvider
│   ├── router.tsx               # route tree; route guards
│   ├── api/
│   │   ├── client.ts            # fetch wrapper: base URL, auth header, single-flight refresh on 401, error normalization
│   │   ├── schema.d.ts          # generated by openapi-typescript (do not edit)
│   │   └── *.ts                 # endpoint functions per resource
│   ├── auth/                    # AuthProvider, useAuth, RequireAuth, RequireBusinessRole
│   ├── features/
│   │   ├── discovery/           # business search & profile
│   │   ├── booking/             # service → employee → slot → confirm wizard
│   │   ├── account/             # login, register, profile
│   │   ├── my-appointments/     # customer dashboard, details, cancel, reschedule
│   │   └── dashboard/           # overview, calendar, appointments, customers, employees,
│   │                            # services, schedules, reports, settings
│   │       └── <feature>/{hooks.ts, components/, pages/}
│   ├── components/ui/           # Button, Input, Select, Card, Modal, Table, Spinner, EmptyState, ErrorState
│   └── lib/                     # timezone/date helpers, money formatting, query keys
```

### 3.2 Conventions
- **Server state only in TanStack Query.** Each feature exposes hooks (`useAppointments(filters)`,
  `useCreateAppointment()`) built on `api/` functions; components never call `fetch` directly.
- Query keys are centralized in `lib/queryKeys.ts`; mutations invalidate the affected keys.
- Auth state (current user, access token in memory) lives in `AuthProvider`; on page load the app
  calls `/auth/refresh` (cookie) to restore the session.
- All times are displayed in the **business** timezone (with the zone shown), not the browser's.
- Every data view handles loading, error (with retry) and empty states via shared components.
- Visual style: plain Tailwind with a few shared pieces (`Card`, `Button`, `TextButton` for row
  actions, `StatusBadge`, `Initials` avatars); indigo accent on slate neutrals, no component
  library or icon set.
- API error envelope → typed `ApiError`; field-level `details` mapped onto form fields.
- **Code splitting by route** (`router.tsx`): only the shell and the discover page are in the entry
  bundle; every other page is a React Router `lazy` route loaded on first visit (shared libraries
  such as the form stack get their own chunk). Entry bundle 349 kB / 110 kB gzip.

## 4. Why a modular monolith, and the scaling path

- **Modular monolith, not microservices.** Booking needs atomic writes across several tables
  (appointment, events, idempotency record, notification outbox, payment refund) under one
  database constraint. A single service with one PostgreSQL database keeps that a local
  transaction. Module boundaries (`router → service → repository/models` per domain) keep the
  option to split later.
- **Scaling path (not deployed; the design allows it):** the API is stateless (JWT access tokens,
  refresh tokens and rate-limit counters in the DB/Redis), so replicas can run behind a load
  balancer. Double-booking safety comes from the database constraint, so it holds across replicas
  without distributed locks. Public availability reads are cached in Redis and could also move to a
  read replica. Celery workers scale horizontally; `SKIP LOCKED` keeps concurrent workers from
  sending the same notification at once.
