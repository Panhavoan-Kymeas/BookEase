# BookEase

Multi-tenant appointment booking platform for service businesses: salons, clinics, trainers,
consultants. Businesses manage staff, services, schedules, breaks and holidays. Customers see live
availability, then book, reschedule, cancel and pay (simulated).

**Stack:** FastAPI · SQLAlchemy 2 · PostgreSQL · Alembic · Redis · Celery · React + TypeScript ·
TanStack Query · Tailwind · Docker Compose

## Highlights

- **No double bookings, even under concurrent requests.** A PostgreSQL exclusion constraint
  (`EXCLUDE USING gist`) rejects overlapping appointments for an employee, buffer time included.
  The database decides atomically, and tests prove it with real concurrent transactions.
- **Tenant isolation in the schema.** Composite foreign keys `(x_id, business_id)` make
  cross-business references impossible. Roles (Owner ⊃ Admin ⊃ Staff) are checked on every request.
- **Timezone- and DST-correct availability** from a pure, unit-tested scheduling engine.
- **Idempotency keys** on booking and payment, stored in the same transaction as the write.
- **Transactional outbox** for emails: Celery workers claim rows with `SKIP LOCKED` and retry with
  backoff.
- **Redis** for versioned availability caching (invalidated after commit) and rate limiting.
  Both fail open if Redis is down.
- **Indexes verified with `EXPLAIN ANALYZE`** on 584k appointments; one query sped up 28×.
- **230 backend tests** on real PostgreSQL (concurrency, tenancy, query counts, query plans) and
  17 frontend tests.
- **Security review** with hardening (headers, input bounds, body limit): see
  [docs/SECURITY.md](docs/SECURITY.md).

## Diagrams

The diagrams are rendered by [draw.io](https://app.diagrams.net) with the diagram embedded in
each PNG, so every image can also be opened and edited in draw.io.

### Entity relationship diagram

Crow's foot notation, generated from the live database schema (audit links to `users`, such as
`booked_by_user_id`, are left out for readability).

![Entity relationship diagram](docs/diagrams/erd.drawio.png)

### Use cases

![Use case diagram](docs/diagrams/use-cases.drawio.png)

### User flows

![User flows](docs/diagrams/user-flow.drawio.png)

## Quick start

Requires Docker with Compose.

```bash
cp .env.example .env        # set SECRET_KEY and POSTGRES_PASSWORD
docker compose up --build   # db, redis, api, worker, beat, frontend, mailpit
```

| What | URL |
|---|---|
| App | http://localhost:5173 |
| API docs (OpenAPI) | http://localhost:8001/docs |
| Emails (Mailpit) | http://localhost:8025 |

Load demo data (two businesses, staff, schedules, ~400 appointments, payments); it prints the
demo logins, e.g. `owner@demo.example.com` / `demo-password-123`:

```bash
docker compose exec api python -m scripts.seed_demo          # add --reset to recreate
```

Run the tests:

```bash
docker compose run --rm api pytest      # backend, real PostgreSQL
docker compose exec frontend pnpm test  # frontend
```

Payments are **simulated**: use test card `tok_success` or `tok_decline`. No real money moves.

## Documentation

| Read | For |
|---|---|
| [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md) | Start here: overview, status, plan |
| [docs/INTERVIEW_GUIDE.md](docs/INTERVIEW_GUIDE.md) | Reading order, code tour, likely questions |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Layers, request flow, scaling path |
| [docs/DATABASE.md](docs/DATABASE.md) | Tables, constraints, index verification |
| [docs/BUSINESS_LOGIC.md](docs/BUSINESS_LOGIC.md) | Availability, booking, payments, notifications |
| [docs/ENGINEERING_DECISIONS.md](docs/ENGINEERING_DECISIONS.md) | Why X and not Y |
| [docs/API.md](docs/API.md) | Endpoints and behaviour |
| [docs/TESTING.md](docs/TESTING.md) | Test strategy and scenario coverage |
| [docs/SECURITY.md](docs/SECURITY.md) | Security review and accepted risks |
| [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) | Running, migrations, troubleshooting |

## Status

All phases (0–7) are complete: foundation, auth and tenancy, staff and schedules, booking,
engineering (idempotency, caching, rate limiting, notifications, index tuning), payments, reports
and dashboard, and hardening (security review, frontend tests, code splitting, demo data). See
[PROJECT_CONTEXT.md](PROJECT_CONTEXT.md#10-implementation-plan-and-status) for details.
