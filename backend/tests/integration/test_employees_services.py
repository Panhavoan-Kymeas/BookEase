import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.employees.models import EmployeeService
from tests.factories import (
    assign,
    auth_headers,
    make_business,
    make_employee,
    make_service,
    make_user,
)


def url(business, suffix: str = "") -> str:
    return f"/api/v1/businesses/{business.id}{suffix}"


# --- Services -----------------------------------------------------------------------------


def test_admin_creates_service_with_decimal_price(client: TestClient, team: dict):
    response = client.post(
        url(team["business"], "/services"),
        headers=auth_headers(team["admin"]),
        json={"name": "Haircut", "duration_minutes": 30, "price": "15", "buffer_minutes": 10},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["price"] == "15.00" and body["buffer_minutes"] == 10 and body["is_active"]


def test_staff_cannot_create_service(client: TestClient, team: dict):
    response = client.post(
        url(team["business"], "/services"),
        headers=auth_headers(team["staff"]),
        json={"name": "Haircut", "duration_minutes": 30, "price": "15.00"},
    )
    assert response.status_code == 403


@pytest.mark.parametrize(
    "payload",
    [
        {"duration_minutes": 0},
        {"duration_minutes": 2000},
        {"price": "-1"},
        {"price": "1.234"},
        {"buffer_minutes": 500},
    ],
)
def test_service_validation(client: TestClient, team: dict, payload: dict):
    body = {"name": "X", "duration_minutes": 30, "price": "10.00", **payload}
    response = client.post(
        url(team["business"], "/services"), json=body, headers=auth_headers(team["owner"])
    )
    assert response.status_code == 422


def test_service_name_unique_per_business(client: TestClient, db_session: Session, team: dict):
    make_service(db_session, team["business"], name="Haircut")
    response = client.post(
        url(team["business"], "/services"),
        headers=auth_headers(team["owner"]),
        json={"name": "Haircut", "duration_minutes": 30, "price": "15.00"},
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "SERVICE_NAME_TAKEN"
    # The same name in another business is fine.
    other = make_business(db_session, owner=team["outsider"])
    assert (
        client.post(
            url(other, "/services"),
            headers=auth_headers(team["outsider"]),
            json={"name": "Haircut", "duration_minutes": 30, "price": "15.00"},
        ).status_code
        == 201
    )


def test_deactivated_service_hidden_publicly(client: TestClient, db_session: Session, team: dict):
    active = make_service(db_session, team["business"], name="Active")
    inactive = make_service(db_session, team["business"], name="Old")
    client.patch(
        url(team["business"], f"/services/{inactive.id}"),
        json={"is_active": False},
        headers=auth_headers(team["admin"]),
    )
    public = client.get(f"/api/v1/public/businesses/{team['business'].id}/services").json()
    assert [s["id"] for s in public] == [str(active.id)]
    assert "buffer_minutes" not in public[0]
    staff_view = client.get(url(team["business"], "/services"), headers=auth_headers(team["staff"]))
    assert len(staff_view.json()) == 2


def test_service_of_other_business_is_404(client: TestClient, db_session: Session, team: dict):
    other = make_business(db_session, owner=team["outsider"])
    foreign = make_service(db_session, other)
    response = client.patch(
        url(team["business"], f"/services/{foreign.id}"),
        json={"price": "1.00"},
        headers=auth_headers(team["owner"]),
    )
    assert response.status_code == 404


# --- Employees ----------------------------------------------------------------------------


def test_create_and_list_employees(client: TestClient, team: dict):
    headers = auth_headers(team["admin"])
    created = client.post(
        url(team["business"], "/employees"),
        headers=headers,
        json={"display_name": "Sam", "email": "sam@example.com"},
    )
    assert created.status_code == 201
    assert created.json()["user_id"] is None and created.json()["service_ids"] == []
    listed = client.get(url(team["business"], "/employees"), headers=auth_headers(team["staff"]))
    assert [e["display_name"] for e in listed.json()] == ["Sam"]


def test_link_employee_to_member_only(client: TestClient, team: dict):
    headers = auth_headers(team["owner"])
    ok = client.post(
        url(team["business"], "/employees"),
        headers=headers,
        json={"display_name": "Me", "user_id": str(team["owner"].id)},
    )
    assert ok.status_code == 201
    dup = client.post(
        url(team["business"], "/employees"),
        headers=headers,
        json={"display_name": "Me again", "user_id": str(team["owner"].id)},
    )
    assert dup.json()["error"]["code"] == "EMPLOYEE_EXISTS"
    outsider = client.post(
        url(team["business"], "/employees"),
        headers=headers,
        json={"display_name": "X", "user_id": str(team["outsider"].id)},
    )
    assert outsider.status_code == 422 and outsider.json()["error"]["code"] == "USER_NOT_MEMBER"


def test_deactivate_employee_hides_from_public(client: TestClient, db_session: Session, team: dict):
    employee = make_employee(db_session, team["business"], display_name="Leaving")
    response = client.patch(
        url(team["business"], f"/employees/{employee.id}"),
        json={"is_active": False},
        headers=auth_headers(team["admin"]),
    )
    assert response.status_code == 200 and response.json()["is_active"] is False
    public = client.get(f"/api/v1/public/businesses/{team['business'].id}/employees")
    assert public.json() == []


def test_staff_cannot_update_employees(client: TestClient, db_session: Session, team: dict):
    employee = make_employee(db_session, team["business"])
    response = client.patch(
        url(team["business"], f"/employees/{employee.id}"),
        json={"display_name": "X"},
        headers=auth_headers(team["staff"]),
    )
    assert response.status_code == 403


def test_assign_services_replaces_set(client: TestClient, db_session: Session, team: dict):
    employee = make_employee(db_session, team["business"])
    cut, color, shave = (make_service(db_session, team["business"]) for _ in range(3))
    path = url(team["business"], f"/employees/{employee.id}/services")
    headers = auth_headers(team["admin"])
    first = client.put(path, json={"service_ids": [str(cut.id), str(color.id)]}, headers=headers)
    assert set(first.json()["service_ids"]) == {str(cut.id), str(color.id)}
    second = client.put(path, json={"service_ids": [str(shave.id)]}, headers=headers)
    assert second.json()["service_ids"] == [str(shave.id)]


def test_cannot_assign_service_of_another_business(
    client: TestClient, db_session: Session, team: dict
):
    employee = make_employee(db_session, team["business"])
    foreign = make_service(db_session, make_business(db_session))
    response = client.put(
        url(team["business"], f"/employees/{employee.id}/services"),
        json={"service_ids": [str(foreign.id)]},
        headers=auth_headers(team["owner"]),
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "UNKNOWN_SERVICES"


def test_database_rejects_cross_tenant_assignment(db_session: Session):
    """Composite FK: even code that bypasses the service layer cannot mix tenants."""
    business_a, business_b = make_business(db_session), make_business(db_session)
    employee = make_employee(db_session, business_a)
    foreign_service = make_service(db_session, business_b)
    with pytest.raises(IntegrityError), db_session.begin_nested():
        db_session.execute(
            insert(EmployeeService).values(
                employee_id=employee.id, service_id=foreign_service.id, business_id=business_a.id
            )
        )


def test_public_employees_filtered_by_service(client: TestClient, db_session: Session, team: dict):
    cut = make_service(db_session, team["business"])
    ann = make_employee(db_session, team["business"], display_name="Ann")
    make_employee(db_session, team["business"], display_name="Bob")
    assign(db_session, ann, cut)
    base = f"/api/v1/public/businesses/{team['business'].id}/employees"
    assert [e["display_name"] for e in client.get(base).json()] == ["Ann", "Bob"]
    filtered = client.get(base, params={"service_id": str(cut.id)}).json()
    assert [e["display_name"] for e in filtered] == ["Ann"]
    assert set(filtered[0]) == {"id", "display_name", "bio"}


def test_employee_of_other_business_is_404(client: TestClient, db_session: Session, team: dict):
    foreign = make_employee(db_session, make_business(db_session))
    response = client.get(
        url(team["business"], f"/employees/{foreign.id}"), headers=auth_headers(team["owner"])
    )
    assert response.status_code == 404


def test_employee_list_query_count_is_constant(
    client: TestClient, db_session: Session, team: dict, count_queries
):
    """N+1 guard: service ids for all employees are loaded in one query."""
    services = [make_service(db_session, team["business"]) for _ in range(3)]

    def measure() -> int:
        with count_queries() as counter:
            assert (
                client.get(
                    url(team["business"], "/employees"), headers=auth_headers(team["staff"])
                ).status_code
                == 200
            )
        return counter.count

    for _ in range(2):
        assign(db_session, make_employee(db_session, team["business"]), *services)
    few = measure()
    for _ in range(10):
        assign(db_session, make_employee(db_session, team["business"]), *services)
    assert measure() == few


def test_unknown_business_for_public_services(client: TestClient):
    assert client.get(f"/api/v1/public/businesses/{uuid.uuid4()}/services").status_code == 404


def test_inactive_user_link_survives(db_session: Session):
    """Sanity: an employee can exist without an account (walk-in style staff)."""
    employee = make_employee(db_session, make_business(db_session))
    assert employee.user_id is None
    assert make_user(db_session).id != employee.id
