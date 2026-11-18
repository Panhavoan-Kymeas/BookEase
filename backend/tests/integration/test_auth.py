from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import clock
from app.core.security import create_access_token, hash_token
from app.modules.auth.models import RefreshToken
from app.modules.auth.router import REFRESH_COOKIE
from app.modules.users.models import User
from tests.factories import DEFAULT_PASSWORD, auth_headers, make_user

REGISTER = "/api/v1/auth/register"
LOGIN = "/api/v1/auth/login"
REFRESH = "/api/v1/auth/refresh"
LOGOUT = "/api/v1/auth/logout"
ME = "/api/v1/users/me"


def register_payload(**overrides: str) -> dict[str, str]:
    return {
        "email": "Jane.Doe@Example.com",
        "password": "a-strong-password",
        "full_name": "Jane Doe",
        **overrides,
    }


def login(client: TestClient, email: str, password: str = DEFAULT_PASSWORD):
    return client.post(LOGIN, json={"email": email, "password": password})


# --- Registration -------------------------------------------------------------------------


def test_register_success(client: TestClient, db_session: Session):
    response = client.post(REGISTER, json=register_payload())
    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "jane.doe@example.com"  # normalized
    assert "password" not in response.text and "password_hash" not in body

    user = db_session.scalar(select(User).where(User.email == "jane.doe@example.com"))
    assert user is not None
    assert user.password_hash.startswith("$argon2id$")
    assert "a-strong-password" not in user.password_hash


def test_register_duplicate_email_is_case_insensitive(client: TestClient):
    assert client.post(REGISTER, json=register_payload()).status_code == 201
    response = client.post(REGISTER, json=register_payload(email="JANE.DOE@example.COM"))
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "EMAIL_TAKEN"


@pytest.mark.parametrize(
    ("field", "value"),
    [("email", "not-an-email"), ("password", "short"), ("full_name", "   ")],
)
def test_register_validation(client: TestClient, field: str, value: str):
    response = client.post(REGISTER, json=register_payload(**{field: value}))
    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["field"] == field


# --- Login --------------------------------------------------------------------------------


def test_login_success_sets_http_only_refresh_cookie(client: TestClient, db_session: Session):
    user = make_user(db_session, email="ann@example.com")
    response = login(client, "ANN@example.com")
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer" and body["expires_in"] == 15 * 60

    cookie = response.headers["set-cookie"]
    assert f"{REFRESH_COOKIE}=" in cookie
    assert "HttpOnly" in cookie and "SameSite=strict" in cookie and "Path=/api/v1/auth" in cookie

    me = client.get(ME, headers={"Authorization": f"Bearer {body['access_token']}"})
    assert me.status_code == 200 and me.json()["id"] == str(user.id)


@pytest.mark.parametrize(
    ("email", "password"),
    [("ann@example.com", "wrong-password"), ("nobody@example.com", DEFAULT_PASSWORD)],
)
def test_login_invalid_credentials_are_indistinguishable(
    client: TestClient, db_session: Session, email: str, password: str
):
    make_user(db_session, email="ann@example.com")
    response = login(client, email, password)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "INVALID_CREDENTIALS"
    assert response.json()["error"]["message"] == "Invalid email or password."


def test_login_inactive_user_rejected(client: TestClient, db_session: Session):
    make_user(db_session, email="gone@example.com", is_active=False)
    assert login(client, "gone@example.com").status_code == 401


# --- Access tokens ------------------------------------------------------------------------


def test_missing_token_is_unauthorized(client: TestClient):
    response = client.get(ME)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"


@pytest.mark.parametrize("header", ["Bearer not-a-jwt", "Basic dXNlcjpwYXNz", "Bearer "])
def test_malformed_token_is_unauthorized(client: TestClient, header: str):
    assert client.get(ME, headers={"Authorization": header}).status_code == 401


def test_expired_token_is_unauthorized(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
):
    user = make_user(db_session)
    past = clock.now() - timedelta(hours=1)
    monkeypatch.setattr(clock, "now", lambda: past)
    token, _ = create_access_token(user.id)  # issued an hour ago, valid for 15 minutes
    monkeypatch.undo()
    headers = {"Authorization": f"Bearer {token}"}

    response = client.get(ME, headers=headers)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "TOKEN_EXPIRED"


def test_token_signed_with_other_key_is_rejected(client: TestClient, db_session: Session):
    import jwt

    user = make_user(db_session)
    forged = jwt.encode(
        {
            "sub": str(user.id),
            "type": "access",
            "iat": clock.now(),
            "exp": clock.now() + timedelta(minutes=5),
        },
        "x" * 40,
        algorithm="HS256",
    )
    response = client.get(ME, headers={"Authorization": f"Bearer {forged}"})
    assert response.status_code == 401


def test_token_of_deactivated_user_is_rejected(client: TestClient, db_session: Session):
    user = make_user(db_session)
    headers = auth_headers(user)
    user.is_active = False
    db_session.flush()
    assert client.get(ME, headers=headers).status_code == 401


# --- Refresh rotation and logout ----------------------------------------------------------


def test_refresh_rotates_token(client: TestClient, db_session: Session):
    make_user(db_session, email="ann@example.com")
    login(client, "ann@example.com")
    first = client.cookies.get(REFRESH_COOKIE)

    response = client.post(REFRESH)
    assert response.status_code == 200
    assert response.json()["access_token"]
    second = client.cookies.get(REFRESH_COOKIE)
    assert second and second != first

    old = db_session.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == hash_token(first))
    )
    assert old is not None and old.revoked_at is not None and old.replaced_by_id is not None


def test_refresh_without_cookie_is_unauthorized(client: TestClient):
    response = client.post(REFRESH)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "INVALID_REFRESH_TOKEN"


def test_refresh_token_reuse_revokes_whole_family(client: TestClient, db_session: Session):
    make_user(db_session, email="ann@example.com")
    login(client, "ann@example.com")
    stolen = client.cookies.get(REFRESH_COOKIE)
    assert client.post(REFRESH).status_code == 200  # legitimate rotation
    current = client.cookies.get(REFRESH_COOKIE)

    # Attacker replays the old token -> rejected, and the legitimate token dies with it.
    client.cookies.clear()
    client.cookies.set(REFRESH_COOKIE, stolen, path="/api/v1/auth")
    assert client.post(REFRESH).status_code == 401

    client.cookies.clear()
    client.cookies.set(REFRESH_COOKIE, current, path="/api/v1/auth")
    assert client.post(REFRESH).status_code == 401


def test_expired_refresh_token_rejected(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
):
    make_user(db_session, email="ann@example.com")
    login(client, "ann@example.com")
    future = clock.now() + timedelta(days=15)
    monkeypatch.setattr(clock, "now", lambda: future)
    assert client.post(REFRESH).status_code == 401


def test_logout_revokes_refresh_token(client: TestClient, db_session: Session):
    make_user(db_session, email="ann@example.com")
    login(client, "ann@example.com")
    token = client.cookies.get(REFRESH_COOKIE)

    response = client.post(LOGOUT)
    assert response.status_code == 204
    assert (
        'bookease_refresh=""' in response.headers["set-cookie"]
        or "Max-Age=0" in response.headers["set-cookie"]
    )

    client.cookies.set(REFRESH_COOKIE, token, path="/api/v1/auth")
    assert client.post(REFRESH).status_code == 401


def test_logout_without_session_is_idempotent(client: TestClient):
    assert client.post(LOGOUT).status_code == 204


def test_cleanup_deletes_only_expired_refresh_tokens(client: TestClient, db_session: Session):
    from app.modules.auth.service import delete_expired_refresh_tokens

    user = make_user(db_session)
    rotated = client.post(LOGIN, json={"email": user.email, "password": DEFAULT_PASSWORD})
    client.post(REFRESH)  # first token is now revoked but not expired (needed for reuse detection)
    assert rotated.status_code == 200
    tokens = list(db_session.scalars(select(RefreshToken).where(RefreshToken.user_id == user.id)))
    assert len(tokens) == 2
    old = next(t for t in tokens if t.revoked_at is not None)
    current = next(t for t in tokens if t.revoked_at is None)
    old.expires_at = clock.now() - timedelta(seconds=1)
    db_session.commit()
    assert delete_expired_refresh_tokens(db_session) == 1
    remaining = db_session.scalars(select(RefreshToken).where(RefreshToken.user_id == user.id))
    assert [t.id for t in remaining] == [current.id]
