from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import clock
from app.modules.businesses.models import BusinessInvitation, BusinessMember
from app.modules.employees.models import Employee
from tests.factories import auth_headers, make_employee, make_user


def invite_url(business) -> str:
    return f"/api/v1/businesses/{business.id}/invitations"


ACCEPT = "/api/v1/invitations/accept"


def test_invite_and_accept_creates_staff_member_and_employee(
    client: TestClient, db_session: Session, team: dict
):
    created = client.post(
        invite_url(team["business"]),
        headers=auth_headers(team["admin"]),
        json={"email": "New.Hire@Example.com"},
    )
    assert created.status_code == 201
    body = created.json()
    assert body["status"] == "PENDING" and body["role"] == "STAFF"
    stored = db_session.get(BusinessInvitation, body["id"])
    assert stored.token_hash != body["token"]  # only the hash is stored

    invitee = make_user(db_session, email="new.hire@example.com", full_name="New Hire")
    accepted = client.post(ACCEPT, json={"token": body["token"]}, headers=auth_headers(invitee))
    assert accepted.status_code == 200 and accepted.json()["role"] == "STAFF"

    employee = db_session.scalar(select(Employee).where(Employee.user_id == invitee.id))
    assert employee is not None and employee.display_name == "New Hire"
    # The token is single-use.
    assert (
        client.post(
            ACCEPT, json={"token": body["token"]}, headers=auth_headers(invitee)
        ).status_code
        == 404
    )


def test_invitation_links_existing_employee(client: TestClient, db_session: Session, team: dict):
    employee = make_employee(db_session, team["business"], display_name="Walk-in Barber")
    token = client.post(
        invite_url(team["business"]),
        headers=auth_headers(team["owner"]),
        json={"email": "barber@example.com", "employee_id": str(employee.id)},
    ).json()["token"]
    invitee = make_user(db_session, email="barber@example.com")
    assert (
        client.post(ACCEPT, json={"token": token}, headers=auth_headers(invitee)).status_code == 200
    )
    db_session.refresh(employee)
    assert employee.user_id == invitee.id


def test_accept_requires_matching_email(client: TestClient, db_session: Session, team: dict):
    token = client.post(
        invite_url(team["business"]),
        headers=auth_headers(team["admin"]),
        json={"email": "intended@example.com"},
    ).json()["token"]
    response = client.post(
        ACCEPT, json={"token": token}, headers=auth_headers(make_user(db_session))
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "INVITATION_EMAIL_MISMATCH"


@pytest.mark.parametrize(
    ("inviter", "role", "expected"),
    [
        ("admin", "ADMIN", 403),
        ("owner", "ADMIN", 201),
        ("staff", "STAFF", 403),
        ("owner", "OWNER", 422),
    ],
)
def test_invitation_role_rules(
    client: TestClient, team: dict, inviter: str, role: str, expected: int
):
    response = client.post(
        invite_url(team["business"]),
        headers=auth_headers(team[inviter]),
        json={"email": "x@example.com", "role": role},
    )
    assert response.status_code == expected


def test_duplicate_open_invitation_and_existing_member(client: TestClient, team: dict):
    headers = auth_headers(team["owner"])
    url = invite_url(team["business"])
    assert client.post(url, json={"email": "dup@example.com"}, headers=headers).status_code == 201
    dup = client.post(url, json={"email": "dup@example.com"}, headers=headers)
    assert dup.status_code == 409 and dup.json()["error"]["code"] == "INVITATION_EXISTS"
    member = client.post(url, json={"email": team["staff"].email}, headers=headers)
    assert member.json()["error"]["code"] == "ALREADY_MEMBER"


def test_revoked_and_expired_invitations_cannot_be_accepted(
    client: TestClient, db_session: Session, team: dict
):
    headers = auth_headers(team["owner"])
    invitee = make_user(db_session, email="late@example.com")

    revoked = client.post(
        invite_url(team["business"]), json={"email": "late@example.com"}, headers=headers
    ).json()
    assert (
        client.delete(
            f"{invite_url(team['business'])}/{revoked['id']}", headers=headers
        ).status_code
        == 204
    )
    assert (
        client.post(
            ACCEPT, json={"token": revoked["token"]}, headers=auth_headers(invitee)
        ).status_code
        == 404
    )

    fresh = client.post(
        invite_url(team["business"]), json={"email": "late@example.com"}, headers=headers
    ).json()
    # Expire it in the database (moving the clock would also invalidate the JWTs).
    stored = db_session.get(BusinessInvitation, fresh["id"])
    stored.expires_at = clock.now() - timedelta(minutes=1)
    db_session.commit()
    assert (
        client.post(
            ACCEPT, json={"token": fresh["token"]}, headers=auth_headers(invitee)
        ).status_code
        == 404
    )
    listed = client.get(invite_url(team["business"]), headers=headers).json()
    assert {i["status"] for i in listed} == {"REVOKED", "EXPIRED"}
    # An expired invitation does not block re-inviting the same email.
    assert (
        client.post(
            invite_url(team["business"]), json={"email": "late@example.com"}, headers=headers
        ).status_code
        == 201
    )
    assert (
        db_session.scalar(select(BusinessMember).where(BusinessMember.user_id == invitee.id))
        is None
    )
