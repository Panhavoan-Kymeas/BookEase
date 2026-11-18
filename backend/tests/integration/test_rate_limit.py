import uuid

import pytest
from fastapi.testclient import TestClient
from redis import RedisError

from app.core import rate_limit
from app.core.config import get_settings
from tests.factories import make_user


@pytest.fixture(autouse=True)
def enabled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "rate_limit_enabled", True)
    monkeypatch.setattr(rate_limit, "KEY_PREFIX", f"rltest:{uuid.uuid4()}")  # isolated counters


def login(client: TestClient, email: str):
    return client.post("/api/v1/auth/login", json={"email": email, "password": "wrong-password"})


def test_login_is_limited_per_ip_and_email(client: TestClient, db_session):
    user = make_user(db_session)
    for _ in range(5):
        assert login(client, user.email).status_code == 401
    blocked = login(client, user.email)
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "RATE_LIMITED"
    assert 0 < int(blocked.headers["Retry-After"]) <= 60
    # Another email from the same IP still has its own (per IP+email) budget.
    assert login(client, "someone-else@example.com").status_code == 401


def test_login_per_ip_limit_across_emails(client: TestClient):
    statuses = [login(client, f"user{i}@example.com").status_code for i in range(21)]
    assert statuses[:20] == [401] * 20 and statuses[20] == 429


def test_limiter_fails_open_when_redis_is_down(
    client: TestClient, db_session, monkeypatch: pytest.MonkeyPatch
):
    class Broken:
        def pipeline(self, **_: object):
            raise RedisError("down")

    monkeypatch.setattr(rate_limit, "get_redis", lambda: Broken())
    user = make_user(db_session)
    assert all(login(client, user.email).status_code == 401 for _ in range(8))


def test_forwarded_for_is_ignored_unless_peer_is_trusted(client: TestClient):
    # The test client's peer ("testclient") is not a trusted proxy: spoofed headers don't help.
    for i in range(20):
        client.post(
            "/api/v1/auth/login",
            json={"email": f"x{i}@example.com", "password": "p"},
            headers={"X-Forwarded-For": f"10.0.0.{i}"},
        )
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "y@example.com", "password": "p"},
        headers={"X-Forwarded-For": "10.0.0.99"},
    )
    assert response.status_code == 429
