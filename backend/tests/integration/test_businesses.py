import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.businesses.models import BusinessMember, BusinessStatus, MemberRole
from tests.factories import add_member, auth_headers, make_business, make_user

BUSINESSES = "/api/v1/businesses"
PUBLIC = "/api/v1/public/businesses"


def create_payload(**overrides: object) -> dict[str, object]:
    return {
        "name": "Café Élégance",
        "timezone": "Europe/Paris",
        "city": "Paris",
        "country": "fr",
        **overrides,
    }


# --- Creation -----------------------------------------------------------------------------


def test_create_business_makes_caller_owner(client: TestClient, db_session: Session):
    user = make_user(db_session)
    response = client.post(BUSINESSES, json=create_payload(), headers=auth_headers(user))
    assert response.status_code == 201
    body = response.json()
    assert body["slug"] == "cafe-elegance"
    assert body["country"] == "FR"
    assert body["status"] == "ACTIVE"
    assert body["slot_interval_minutes"] == 15

    member = db_session.scalar(
        select(BusinessMember).where(BusinessMember.business_id == uuid.UUID(body["id"]))
    )
    assert member is not None and member.user_id == user.id and member.role == MemberRole.OWNER


def test_duplicate_names_get_unique_slugs(client: TestClient, db_session: Session):
    headers = auth_headers(make_user(db_session))
    first = client.post(BUSINESSES, json=create_payload(), headers=headers).json()
    second = client.post(BUSINESSES, json=create_payload(), headers=headers).json()
    assert first["slug"] == "cafe-elegance"
    assert second["slug"].startswith("cafe-elegance-") and second["slug"] != first["slug"]


@pytest.mark.parametrize(
    "payload",
    [{"timezone": "Mars/Olympus"}, {"name": ""}, {"currency": "usd"}, {"website": "not a url"}],
)
def test_create_business_validation(client: TestClient, db_session: Session, payload: dict):
    response = client.post(
        BUSINESSES, json=create_payload(**payload), headers=auth_headers(make_user(db_session))
    )
    assert response.status_code == 422


def test_create_business_requires_auth(client: TestClient):
    assert client.post(BUSINESSES, json=create_payload()).status_code == 401


# --- Settings and RBAC --------------------------------------------------------------------


@pytest.fixture
def team(db_session: Session) -> dict:
    owner, admin, staff, outsider = (make_user(db_session) for _ in range(4))
    business = make_business(db_session, owner=owner)
    add_member(db_session, business, admin, MemberRole.ADMIN)
    add_member(db_session, business, staff, MemberRole.STAFF)
    return {
        "business": business,
        "owner": owner,
        "admin": admin,
        "staff": staff,
        "outsider": outsider,
    }


@pytest.mark.parametrize(
    ("who", "expected"), [("owner", 200), ("admin", 200), ("staff", 200), ("outsider", 403)]
)
def test_view_business_requires_membership(client: TestClient, team: dict, who: str, expected: int):
    response = client.get(f"{BUSINESSES}/{team['business'].id}", headers=auth_headers(team[who]))
    assert response.status_code == expected


@pytest.mark.parametrize(
    ("who", "expected"), [("owner", 200), ("admin", 200), ("staff", 403), ("outsider", 403)]
)
def test_update_settings_requires_admin(client: TestClient, team: dict, who: str, expected: int):
    response = client.patch(
        f"{BUSINESSES}/{team['business'].id}",
        json={"slot_interval_minutes": 30},
        headers=auth_headers(team[who]),
    )
    assert response.status_code == expected
    if expected == 200:
        assert response.json()["slot_interval_minutes"] == 30


def test_update_rejects_invalid_settings(client: TestClient, team: dict):
    headers = auth_headers(team["owner"])
    url = f"{BUSINESSES}/{team['business'].id}"
    assert client.patch(url, json={"slot_interval_minutes": 7}, headers=headers).status_code == 422
    assert client.patch(url, json={"name": None}, headers=headers).status_code == 422
    assert (
        client.patch(url, json={"booking_max_advance_days": 0}, headers=headers).status_code == 422
    )


def test_unknown_business_is_404(client: TestClient, team: dict):
    response = client.get(f"{BUSINESSES}/{uuid.uuid4()}", headers=auth_headers(team["owner"]))
    assert response.status_code == 404


# --- Members ------------------------------------------------------------------------------


def test_members_list_requires_admin(client: TestClient, team: dict):
    url = f"{BUSINESSES}/{team['business'].id}/members"
    assert client.get(url, headers=auth_headers(team["staff"])).status_code == 403
    response = client.get(url, headers=auth_headers(team["admin"]))
    assert response.status_code == 200
    assert {m["role"] for m in response.json()} == {"OWNER", "ADMIN", "STAFF"}


def _member_id(db: Session, business, user) -> uuid.UUID:
    return db.scalar(
        select(BusinessMember.id).where(
            BusinessMember.business_id == business.id, BusinessMember.user_id == user.id
        )
    )


def test_only_owner_changes_roles(client: TestClient, db_session: Session, team: dict):
    staff_member = _member_id(db_session, team["business"], team["staff"])
    url = f"{BUSINESSES}/{team['business'].id}/members/{staff_member}"
    assert (
        client.patch(url, json={"role": "ADMIN"}, headers=auth_headers(team["admin"])).status_code
        == 403
    )
    response = client.patch(url, json={"role": "ADMIN"}, headers=auth_headers(team["owner"]))
    assert response.status_code == 200 and response.json()["role"] == "ADMIN"


def test_role_change_takes_effect_immediately(client: TestClient, db_session: Session, team: dict):
    """Roles are not baked into the JWT: a demoted admin loses access with the same token."""
    admin_headers = auth_headers(team["admin"])
    url = f"{BUSINESSES}/{team['business'].id}"
    assert client.patch(url, json={"description": "x"}, headers=admin_headers).status_code == 200
    admin_member = _member_id(db_session, team["business"], team["admin"])
    client.patch(
        f"{url}/members/{admin_member}", json={"role": "STAFF"}, headers=auth_headers(team["owner"])
    )
    assert client.patch(url, json={"description": "y"}, headers=admin_headers).status_code == 403


def test_last_owner_cannot_be_demoted_or_removed(
    client: TestClient, db_session: Session, team: dict
):
    owner_member = _member_id(db_session, team["business"], team["owner"])
    url = f"{BUSINESSES}/{team['business'].id}/members/{owner_member}"
    headers = auth_headers(team["owner"])
    demote = client.patch(url, json={"role": "ADMIN"}, headers=headers)
    assert demote.status_code == 409 and demote.json()["error"]["code"] == "LAST_OWNER"
    assert client.delete(url, headers=headers).status_code == 409

    # With a second owner, the first one can step down.
    add_member(db_session, team["business"], make_user(db_session), MemberRole.OWNER)
    assert client.patch(url, json={"role": "ADMIN"}, headers=headers).status_code == 200


def test_owner_removes_member(client: TestClient, db_session: Session, team: dict):
    staff_member = _member_id(db_session, team["business"], team["staff"])
    url = f"{BUSINESSES}/{team['business'].id}/members/{staff_member}"
    assert client.delete(url, headers=auth_headers(team["owner"])).status_code == 204
    assert (
        client.get(
            f"{BUSINESSES}/{team['business'].id}", headers=auth_headers(team["staff"])
        ).status_code
        == 403
    )


def test_member_ids_are_scoped_to_business(client: TestClient, db_session: Session, team: dict):
    """A member id from business B cannot be modified through business A's URL."""
    other = make_business(db_session, owner=team["outsider"])
    other_member = _member_id(db_session, other, team["outsider"])
    response = client.delete(
        f"{BUSINESSES}/{team['business'].id}/members/{other_member}",
        headers=auth_headers(team["owner"]),
    )
    assert response.status_code == 404


# --- Public discovery ---------------------------------------------------------------------


def test_public_listing_shows_only_active_and_hides_settings(
    client: TestClient, db_session: Session
):
    make_business(db_session, name="Zen Spa", city="Lisbon")
    make_business(db_session, name="Closed Barber", status=BusinessStatus.INACTIVE)
    response = client.get(PUBLIC, params={"q": "Spa"})
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1 and body["items"][0]["name"] == "Zen Spa"
    assert "auto_confirm_bookings" not in body["items"][0]
    assert client.get(PUBLIC, params={"q": "Closed"}).json()["total"] == 0


def test_public_search_escapes_like_wildcards(client: TestClient, db_session: Session):
    make_business(db_session, name="Plain Name")
    assert client.get(PUBLIC, params={"q": "%"}).json()["total"] == 0


def test_public_listing_pagination(client: TestClient, db_session: Session):
    for i in range(5):
        make_business(db_session, name=f"Paged {i}", city="Pagetown")
    page = client.get(PUBLIC, params={"city": "pagetown", "limit": 2, "offset": 2}).json()
    assert page["total"] == 5 and page["limit"] == 2 and page["offset"] == 2
    assert [b["name"] for b in page["items"]] == ["Paged 2", "Paged 3"]
    assert client.get(PUBLIC, params={"limit": 101}).status_code == 422


def test_public_profile_hides_inactive(client: TestClient, db_session: Session):
    active = make_business(db_session)
    inactive = make_business(db_session, status=BusinessStatus.INACTIVE)
    assert client.get(f"{PUBLIC}/{active.id}").status_code == 200
    assert client.get(f"{PUBLIC}/{inactive.id}").status_code == 404
