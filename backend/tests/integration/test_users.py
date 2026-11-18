from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.auth.models import RefreshToken
from app.modules.businesses.models import MemberRole
from tests.factories import DEFAULT_PASSWORD, add_member, auth_headers, make_business, make_user

ME = "/api/v1/users/me"


def test_update_profile(client: TestClient, db_session: Session):
    user = make_user(db_session)
    response = client.patch(
        ME, json={"full_name": "  New Name ", "phone": "+1 555 0100"}, headers=auth_headers(user)
    )
    assert response.status_code == 200
    assert response.json()["full_name"] == "New Name"
    assert response.json()["phone"] == "+1 555 0100"


def test_profile_cannot_clear_name(client: TestClient, db_session: Session):
    user = make_user(db_session)
    response = client.patch(ME, json={"full_name": None}, headers=auth_headers(user))
    assert response.status_code == 422


def test_change_password_requires_current_and_revokes_sessions(
    client: TestClient, db_session: Session
):
    user = make_user(db_session, email="pw@example.com")
    client.post(
        "/api/v1/auth/login", json={"email": "pw@example.com", "password": DEFAULT_PASSWORD}
    )

    wrong = client.post(
        f"{ME}/password",
        headers=auth_headers(user),
        json={"current_password": "nope", "new_password": "another-long-pass"},
    )
    assert wrong.status_code == 422 and wrong.json()["error"]["code"] == "INVALID_PASSWORD"

    ok = client.post(
        f"{ME}/password",
        headers=auth_headers(user),
        json={"current_password": DEFAULT_PASSWORD, "new_password": "another-long-pass"},
    )
    assert ok.status_code == 204
    tokens = db_session.scalars(select(RefreshToken).where(RefreshToken.user_id == user.id)).all()
    assert tokens and all(t.revoked_at is not None for t in tokens)
    assert client.post("/api/v1/auth/refresh").status_code == 401
    login = client.post(
        "/api/v1/auth/login", json={"email": "pw@example.com", "password": "another-long-pass"}
    )
    assert login.status_code == 200


def test_my_businesses_lists_memberships_with_roles(client: TestClient, db_session: Session):
    user = make_user(db_session)
    owned = make_business(db_session, owner=user, name="Alpha Salon")
    staffed = make_business(db_session, name="Beta Clinic")
    add_member(db_session, staffed, user, MemberRole.STAFF)
    make_business(db_session, name="Unrelated")

    response = client.get(f"{ME}/businesses", headers=auth_headers(user))
    assert response.status_code == 200
    assert [(m["business"]["id"], m["role"]) for m in response.json()] == [
        (str(owned.id), "OWNER"),
        (str(staffed.id), "STAFF"),
    ]
