# BookEase

Multi-tenant appointment booking platform for service businesses (salons, clinics, trainers,
consultants…). Built with FastAPI, SQLAlchemy 2.0, PostgreSQL, Redis, Celery and React + TypeScript.

Focus: correct business rules, database-enforced integrity (no double bookings, even under
concurrent requests), tenant isolation, caching, rate limiting, idempotency and background jobs.

> **Status:** design phase — no runnable code yet. See [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md)
> for the architecture, the implementation plan and the current status.

## Documentation
- [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md) — start here
- [docs/](docs/) — architecture, database, API, business logic, engineering decisions, development, testing
