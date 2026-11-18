# Working rules for AI-assisted development

Read [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md) first — it is the source of truth for the current
state, design and plan. The original brief is in [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md)
(sections 9.3 and 11 contain mandatory documentation and working rules).

Every task:
1. Inspect existing docs and code before changing anything; never overwrite work you don't understand.
2. Work in the current phase only (see the plan in PROJECT_CONTEXT.md §10); don't skip foundations.
3. Keep layers separate: `router.py` (HTTP) → `service.py` (rules, transactions) → `repository.py`
   (queries) → `models.py`; `schemas.py` for Pydantic. Services never import FastAPI.
4. Schema changes only through reviewed Alembic migrations; update docs/DATABASE.md and the ER
   diagram in PROJECT_CONTEXT.md in the same task.
5. Update API.md, BUSINESS_LOGIC.md, ENGINEERING_DECISIONS.md, TESTING.md as affected, and always
   update the implementation status in PROJECT_CONTEXT.md.
6. Never mark something complete unless implementation **and** tests are done. Never document
   unimplemented behaviour as existing; record assumptions and open issues explicitly.
7. Integration tests run against real PostgreSQL (never SQLite).
8. No secrets in code; configuration via environment variables only.
9. No new dependencies without a clear, documented reason.
10. End each substantial task with a development summary: what changed, files touched, functionality,
    tests added/run, docs updated, what remains.
