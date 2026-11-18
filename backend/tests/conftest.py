"""Shared fixtures.

Integration tests run against a real PostgreSQL test database (TEST_DATABASE_URL), whose schema is
built by running the Alembic migrations. Each test runs inside a transaction that is rolled back
afterwards; service-level `commit()` calls only release a SAVEPOINT (see docs/TESTING.md).
"""

import os

os.environ["ENVIRONMENT"] = "test"  # must be set before the app's settings are first loaded
# The test client talks plain http://testserver, which would drop a Secure cookie.
os.environ["REFRESH_COOKIE_SECURE"] = "false"
# Counters would leak between tests; rate-limit tests enable it explicitly (test_rate_limit.py).
os.environ["RATE_LIMIT_ENABLED"] = "false"
os.environ["CACHE_ENABLED"] = "false"  # enabled explicitly in test_cache.py
os.environ["NOTIFICATIONS_DISPATCH_ENABLED"] = "false"  # tests call deliver() directly

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass

import pytest
from alembic import command
from argon2 import PasswordHasher
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.orm import Session

from app.core import security
from app.core.config import get_settings
from app.core.database import get_db
from app.main import app
from tests.helpers import alembic_config


@pytest.fixture(scope="session")
def test_database_url() -> str:
    settings = get_settings()
    url = settings.test_database_url
    if not url:
        pytest.exit("TEST_DATABASE_URL is not set; integration tests need PostgreSQL.", 2)
    if url == settings.database_url:
        pytest.exit("TEST_DATABASE_URL must differ from DATABASE_URL (tests wipe the schema).", 2)
    return url


@pytest.fixture(scope="session")
def engine(test_database_url: str) -> Iterator[Engine]:
    """Fresh schema per test session, created by the migrations themselves."""
    engine = create_engine(test_database_url)
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA IF EXISTS public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    command.upgrade(alembic_config(test_database_url), "head")
    yield engine
    engine.dispose()


@pytest.fixture
def db_session(engine: Engine) -> Iterator[Session]:
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(
        bind=connection,
        join_transaction_mode="create_savepoint",
        expire_on_commit=False,
        autoflush=False,
    )
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture
def client(db_session: Session) -> Iterator[TestClient]:
    app.dependency_overrides[get_db] = lambda: db_session
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


@pytest.fixture(autouse=True)
def fast_password_hashing(monkeypatch: pytest.MonkeyPatch) -> None:
    """Production Argon2 parameters are deliberately slow; tests use the cheapest valid ones."""
    monkeypatch.setattr(
        security, "_hasher", PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)
    )


@dataclass
class QueryCounter:
    count: int = 0


@pytest.fixture
def count_queries(engine: Engine):
    """Counts SQL statements executed inside the context (N+1 detection)."""

    @contextmanager
    def counter() -> Iterator[QueryCounter]:
        result = QueryCounter()

        def before_execute(*_args: object, **_kwargs: object) -> None:
            result.count += 1

        event.listen(engine, "before_cursor_execute", before_execute)
        try:
            yield result
        finally:
            event.remove(engine, "before_cursor_execute", before_execute)

    return counter
