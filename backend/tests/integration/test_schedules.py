import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.factories import auth_headers, make_business, make_employee

WEEK = {
    "intervals": [
        {"weekday": 1, "start_time": "09:00", "end_time": "12:00"},
        {"weekday": 1, "start_time": "13:00", "end_time": "17:00"},  # split shift
        {"weekday": 3, "start_time": "10:00", "end_time": "18:00"},
    ]
}


def hours_url(business, employee, kind: str = "working-hours") -> str:
    return f"/api/v1/businesses/{business.id}/employees/{employee.id}/{kind}"


def exceptions_url(business) -> str:
    return f"/api/v1/businesses/{business.id}/availability-exceptions"


@pytest.fixture
def employee(db_session: Session, team: dict):
    return make_employee(db_session, team["business"], user=team["staff"], display_name="Staffer")


@pytest.mark.parametrize("kind", ["working-hours", "breaks"])
def test_admin_replaces_weekly_schedule(client: TestClient, team: dict, employee, kind: str):
    url = hours_url(team["business"], employee, kind)
    response = client.put(url, json=WEEK, headers=auth_headers(team["admin"]))
    assert response.status_code == 200
    assert [(i["weekday"], i["start_time"]) for i in response.json()] == [
        (1, "09:00:00"),
        (1, "13:00:00"),
        (3, "10:00:00"),
    ]
    # Replacing again is a full replacement, not an append.
    client.put(url, json={"intervals": WEEK["intervals"][:1]}, headers=auth_headers(team["admin"]))
    assert len(client.get(url, headers=auth_headers(team["staff"])).json()) == 1


def test_staff_edits_only_own_schedule(
    client: TestClient, db_session: Session, team: dict, employee
):
    assert (
        client.put(
            hours_url(team["business"], employee), json=WEEK, headers=auth_headers(team["staff"])
        ).status_code
        == 200
    )
    colleague = make_employee(db_session, team["business"], display_name="Colleague")
    response = client.put(
        hours_url(team["business"], colleague), json=WEEK, headers=auth_headers(team["staff"])
    )
    assert response.status_code == 403


@pytest.mark.parametrize(
    "intervals",
    [
        [
            {"weekday": 1, "start_time": "09:00", "end_time": "12:00"},
            {"weekday": 1, "start_time": "11:00", "end_time": "14:00"},
        ],  # overlap
        [{"weekday": 2, "start_time": "17:00", "end_time": "09:00"}],  # overnight
        [{"weekday": 8, "start_time": "09:00", "end_time": "10:00"}],  # bad weekday
        [{"weekday": 1, "start_time": "09:00:30", "end_time": "10:00"}],  # seconds
    ],
)
def test_weekly_schedule_validation(client: TestClient, team: dict, employee, intervals):
    response = client.put(
        hours_url(team["business"], employee),
        json={"intervals": intervals},
        headers=auth_headers(team["admin"]),
    )
    assert response.status_code == 422


def test_schedule_of_foreign_employee_is_404(client: TestClient, db_session: Session, team: dict):
    foreign = make_employee(db_session, make_business(db_session))
    assert (
        client.get(
            hours_url(team["business"], foreign), headers=auth_headers(team["owner"])
        ).status_code
        == 404
    )


# --- Exceptions ---------------------------------------------------------------------------


def test_business_wide_holiday_requires_admin(client: TestClient, team: dict):
    holiday = {
        "kind": "UNAVAILABLE",
        "start_date": "2026-12-25",
        "end_date": "2026-12-26",
        "reason": "Holidays",
    }
    url = exceptions_url(team["business"])
    assert client.post(url, json=holiday, headers=auth_headers(team["staff"])).status_code == 403
    created = client.post(url, json=holiday, headers=auth_headers(team["admin"]))
    assert created.status_code == 201 and created.json()["employee_id"] is None


def test_staff_creates_own_day_off_and_custom_hours(client: TestClient, team: dict, employee):
    url = exceptions_url(team["business"])
    headers = auth_headers(team["staff"])
    day_off = {
        "employee_id": str(employee.id),
        "kind": "UNAVAILABLE",
        "start_date": "2026-12-01",
        "end_date": "2026-12-01",
    }
    custom = {
        "employee_id": str(employee.id),
        "kind": "CUSTOM_HOURS",
        "start_date": "2026-12-02",
        "end_date": "2026-12-04",
        "start_time": "12:00",
        "end_time": "16:00",
    }
    assert client.post(url, json=day_off, headers=headers).status_code == 201
    assert client.post(url, json=custom, headers=headers).status_code == 201


@pytest.mark.parametrize(
    "payload",
    [
        {"kind": "CUSTOM_HOURS", "start_date": "2026-12-02", "end_date": "2026-12-02"},  # no times
        {"kind": "UNAVAILABLE", "start_date": "2026-12-05", "end_date": "2026-12-01"},  # reversed
        {
            "kind": "UNAVAILABLE",
            "start_date": "2026-12-01",
            "end_date": "2026-12-01",
            "start_time": "10:00",
        },  # one time
        {"kind": "UNAVAILABLE", "start_date": "2026-01-01", "end_date": "2027-06-01"},  # too long
    ],
)
def test_exception_validation(client: TestClient, team: dict, employee, payload: dict):
    response = client.post(
        exceptions_url(team["business"]),
        json={"employee_id": str(employee.id), **payload},
        headers=auth_headers(team["admin"]),
    )
    assert response.status_code == 422


def test_custom_hours_cannot_be_business_wide(client: TestClient, team: dict):
    response = client.post(
        exceptions_url(team["business"]),
        headers=auth_headers(team["owner"]),
        json={
            "kind": "CUSTOM_HOURS",
            "start_date": "2026-12-02",
            "end_date": "2026-12-02",
            "start_time": "10:00",
            "end_time": "12:00",
        },
    )
    assert response.status_code == 422


def test_list_exceptions_for_employee_includes_business_closures(
    client: TestClient, db_session: Session, team: dict, employee
):
    url = exceptions_url(team["business"])
    admin = auth_headers(team["admin"])
    other = make_employee(db_session, team["business"])
    for body in (
        {"kind": "UNAVAILABLE", "start_date": "2026-12-25", "end_date": "2026-12-25"},
        {
            "employee_id": str(employee.id),
            "kind": "UNAVAILABLE",
            "start_date": "2026-12-10",
            "end_date": "2026-12-11",
        },
        {
            "employee_id": str(other.id),
            "kind": "UNAVAILABLE",
            "start_date": "2026-12-10",
            "end_date": "2026-12-10",
        },
        {
            "employee_id": str(employee.id),
            "kind": "UNAVAILABLE",
            "start_date": "2027-02-01",
            "end_date": "2027-02-01",
        },
    ):
        assert client.post(url, json=body, headers=admin).status_code == 201

    page = client.get(
        url,
        headers=admin,
        params={
            "employee_id": str(employee.id),
            "date_from": "2026-12-01",
            "date_to": "2026-12-31",
        },
    ).json()
    assert page["total"] == 2
    assert [e["start_date"] for e in page["items"]] == ["2026-12-10", "2026-12-25"]


def test_delete_exception_permissions_and_tenancy(
    client: TestClient, db_session: Session, team: dict, employee
):
    url = exceptions_url(team["business"])
    holiday = client.post(
        url,
        headers=auth_headers(team["owner"]),
        json={"kind": "UNAVAILABLE", "start_date": "2026-12-25", "end_date": "2026-12-25"},
    ).json()
    assert (
        client.delete(f"{url}/{holiday['id']}", headers=auth_headers(team["staff"])).status_code
        == 403
    )
    other_business = make_business(db_session, owner=team["outsider"])
    assert (
        client.delete(
            f"{exceptions_url(other_business)}/{holiday['id']}",
            headers=auth_headers(team["outsider"]),
        ).status_code
        == 404
    )
    assert (
        client.delete(f"{url}/{holiday['id']}", headers=auth_headers(team["admin"])).status_code
        == 204
    )
