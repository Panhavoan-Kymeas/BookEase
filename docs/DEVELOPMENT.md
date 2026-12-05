# Development

## 1. Prerequisites
- Docker ≥ 24 with Docker Compose v2 — everything runs in containers.
- Optional, for running tools outside Docker / editor integration: Python 3.13 +
  [uv](https://docs.astral.sh/uv/), Node.js ≥ 22.22 + pnpm 11.

## 2. Environment variables
Copy `.env.example` to `.env` (never commit `.env`) and set `SECRET_KEY` and `POSTGRES_PASSWORD`
(also inside `DATABASE_URL` / `TEST_DATABASE_URL`). Settings are read by
`backend/app/core/config.py` (pydantic-settings). Outside `development`, the app refuses to start
with a default or short (< 32 chars) `SECRET_KEY`.

| Variable | Purpose | Example / default |
|---|---|---|
| `ENVIRONMENT` | `development` / `test` / `production` | `development` |
| `LOG_LEVEL` | root log level | `INFO` |
| `SECRET_KEY` | JWT signing key (≥ 32 chars) | `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `ACCESS_TOKEN_TTL_MINUTES` | access token lifetime | `15` |
| `REFRESH_TOKEN_TTL_DAYS` | refresh token lifetime | `14` |
| `REFRESH_COOKIE_SECURE` | `Secure` flag on the refresh cookie (browsers accept it on `http://localhost`) | `true` |
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | database credentials (used by the `db` container) | `bookease` / *(set)* / `bookease` |
| `DATABASE_URL` | SQLAlchemy URL | `postgresql+psycopg://bookease:***@db:5432/bookease` |
| `TEST_DATABASE_URL` | test DB — **wiped on every test run**, must differ from `DATABASE_URL` | `…/bookease_test` |
| `DB_POOL_SIZE` / `DB_MAX_OVERFLOW` | connection pool | `10` / `20` |
| `REDIS_URL` | cache + rate limiting | `redis://redis:6379/0` |
| `CELERY_BROKER_URL` | Celery broker | `redis://redis:6379/1` |
| `EMAIL_BACKEND` | `console` or `smtp` | `smtp` (Mailpit) |
| `SMTP_HOST` / `SMTP_PORT` / `EMAIL_FROM` | dev SMTP | `mailpit` / `1025` / `no-reply@bookease.local` |
| `CORS_ORIGINS` | comma-separated origins (only needed without the Vite proxy) | `http://localhost:5173` |
| `TRUSTED_PROXIES` | comma-separated proxy IPs allowed to set `X-Forwarded-For` | empty |
| `RATE_LIMIT_ENABLED` | Redis fixed-window rate limiting | `true` |
| `CACHE_ENABLED` | Redis cache for public availability | `true` |
| `VITE_DEMO_LOGINS` | frontend build flag: show the clickable demo accounts on the login page outside development (for a deployed demo; never for real users) | unset |
| `API_HOST_PORT`, `DB_HOST_PORT`, `REDIS_HOST_PORT`, `FRONTEND_HOST_PORT`, `MAILPIT_UI_HOST_PORT` | host port mappings | `8001`, `5432`, `6380`, `5173`, `8025` |

> **Port note:** host ports `6379` and `8000` were already taken on the original development
> machine, so Redis is published on `6380` and the API on `8001`. Container-internal ports are the
> standard ones.

## 3. Running

```bash
cp .env.example .env            # set SECRET_KEY and POSTGRES_PASSWORD
docker compose up --build       # db, redis, api, worker, beat, frontend, mailpit
```

| Service | URL |
|---|---|
| Frontend | http://localhost:5173 |
| API through the frontend proxy | http://localhost:5173/api/v1/health/ready |
| API directly / OpenAPI docs | http://localhost:8001/docs |
| Mailpit UI | http://localhost:8025 |

The `api` container runs `alembic upgrade head` before starting uvicorn with `--reload`. Backend and
frontend source directories are bind-mounted, so code changes reload automatically. After changing
dependencies, rebuild: `docker compose up --build`. For **frontend** dependency changes also renew
the container's anonymous `node_modules` volume, otherwise pnpm refuses to start on stale modules:
`docker compose up -d --build -V frontend`. **Backend dependency changes need the `worker` and
`beat` images rebuilt too** (`docker compose up -d --build api worker beat`) — they share the
backend image but are separate containers.

Emails (booking, cancellation, reschedule, reminders, invitations) are delivered by the worker to
Mailpit: open http://localhost:8025.

### Database
- The test database (`<POSTGRES_DB>_test`) is created by `infra/postgres/init/01-create-test-database.sh`,
  which PostgreSQL runs **only when the data volume is first created**. To recreate everything:
  `docker compose down -v && docker compose up --build` (deletes all local data).
- `psql`: `docker compose exec db psql -U bookease bookease`

### Migrations
```bash
docker compose exec api alembic upgrade head
docker compose exec api alembic revision --autogenerate -m "describe change"   # then REVIEW by hand
docker compose exec api alembic downgrade -1
```
Autogenerate does not reliably handle exclusion constraints, partial-index predicates or
extensions — write those explicitly. The test `test_models_match_migrations` fails if models and
migrations drift apart.

### Celery
```bash
docker compose logs -f worker beat
docker compose exec worker celery -A app.worker.celery_app inspect ping
```

### Running outside Docker
```bash
docker compose up -d db redis mailpit
cd backend && uv sync
DATABASE_URL=postgresql+psycopg://bookease:***@localhost:5432/bookease \
TEST_DATABASE_URL=postgresql+psycopg://bookease:***@localhost:5432/bookease_test \
REDIS_URL=redis://localhost:6380/0 CELERY_BROKER_URL=redis://localhost:6380/1 SECRET_KEY=... \
uv run uvicorn app.main:app --reload --port 8001

cd frontend && pnpm install && pnpm dev    # proxies /api to http://localhost:8001
```

### Demo data
`docker compose exec api python -m scripts.seed_demo` creates two businesses (hair studio with
auto-confirm, clinic without), staff with weekly hours and lunch breaks, walk-in customers, a
public holiday, and appointments from 3 weeks ago to 2 weeks ahead with payments. It is
deterministic, only touches `@demo.example.com` users and `demo-*` businesses, skips if present
(`--reset` recreates) and refuses to run in production. Password for all demo logins:
`demo-password-123`. In development the login page lists the demo accounts (click to fill in);
the list lives in `frontend/src/features/account/demoAccounts.ts` and must match the script.

## 4. Quality checks
```bash
docker compose run --rm api pytest                      # backend tests (see TESTING.md)
docker compose run --rm api ruff check . && docker compose run --rm api ruff format --check .
cd frontend && pnpm lint && pnpm typecheck && pnpm format:check && pnpm test && pnpm build
```

## 4a. Diagrams

`docs/diagrams/*.drawio.png` are exported by draw.io with the diagram embedded, so they also open
for editing in draw.io. Regenerate with `scripts/diagrams/build.sh` (standard-library Python plus
draw.io desktop, `drawio` on PATH or the Flatpak; needs the `db` container running and migrated).
ERD tables are placed by hand (`LAYOUT` in `erd.py`, each child next to its parent; adjust it when
adding a table) and the lines are routed automatically (`router.py`, grid A* that avoids overlaps). After a migration run `scripts/diagrams/build.sh erd`, which rebuilds only the ERD from
the live schema. The use-case and user-flow diagrams are also generated, but if you edit them in
draw.io, don't regenerate them (that would overwrite your edits).

## 5. Conventions
- Python: ruff (lint + format, line length 100), type hints everywhere, `snake_case`.
- TypeScript: strict mode, ESLint + Prettier, `PascalCase` components, `camelCase` functions.
- Add dependencies with exact pins: `uv add --bounds exact <pkg>` / `pnpm add -E <pkg>`, and
  record the reason in ENGINEERING_DECISIONS.md if it is a new library.
- Schema changes always come with a migration and a docs update.
- Commits: small, focused, conventional messages; never commit `.env` or secrets.
