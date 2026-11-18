"""Walk-in customers and booking on behalf of a customer (docs/BUSINESS_LOGIC.md §7a)."""

import uuid
from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core import clock
from tests.booking import NOW, at, book
from tests.factories import auth_headers

CLOCK = {"now": NOW}


@pytest.fixture(autouse=True)
def frozen_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    CLOCK["now"] = NOW
    monkeypatch.setattr(clock, "now", lambda: CLOCK["now"])


def customers_url(shop: dict) -> str:
    return f"/api/v1/businesses/{shop['business'].id}/customers"


def walk_in(client: TestClient, shop: dict, **fields) -> dict:
    body = {"full_name": "Walter Walkin", **fields}
    response = client.post(customers_url(shop), json=body, headers=auth_headers(shop["staff"]))
    assert response.status_code == 201, response.text
    return response.json()


def book_for(
    client: TestClient,
    shop: dict,
    who: str,
    customer_id: str,
    start: datetime,
    employee=None,
    key: str | None = None,
):
    body = {
        "customer_id": customer_id,
        "service_id": str(shop["service"].id),
        "start_at": start.isoformat(),
    }
    if employee is not None:
        body["employee_id"] = str(employee.id)
    headers = auth_headers(shop[who])
    if key:
        headers["Idempotency-Key"] = key
    return client.post(
        f"/api/v1/businesses/{shop['business'].id}/appointments", json=body, headers=headers
    )


def test_create_walk_in_customer(client: TestClient, shop: dict):
    created = walk_in(client, shop, email="Walter@Example.com", phone="+855 12 345 678")
    assert created["email"] == "walter@example.com" and created["user_id"] is None
    duplicate = client.post(
        customers_url(shop),
        json={"full_name": "W", "email": "walter@example.com"},
        headers=auth_headers(shop["admin"]),
    )
    assert duplicate.status_code == 409 and duplicate.json()["error"]["code"] == "CUSTOMER_EXISTS"
    assert walk_in(client, shop, full_name="No Email")["email"] is None
    outsider = client.post(
        customers_url(shop), json={"full_name": "X"}, headers=auth_headers(shop["outsider"])
    )
    assert outsider.status_code == 403


def test_admin_books_walk_in_confirmed_even_without_auto_confirm(
    client: TestClient, db_session: Session, shop: dict
):
    shop["business"].auto_confirm_bookings = False
    db_session.commit()
    customer = walk_in(client, shop)
    response = book_for(client, shop, "admin", customer["id"], at(10))  # automatic employee
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "CONFIRMED" and body["customer"]["id"] == customer["id"]
    events = client.get(
        f"/api/v1/appointments/{body['id']}/events", headers=auth_headers(shop["admin"])
    ).json()
    assert events[0]["data"]["on_behalf"] is True
    # The slot is really taken: the same employee cannot be double booked by a customer.
    clash = book(
        client,
        shop,
        at(10),
        employee=next(
            e for e in (shop["anna"], shop["ben"]) if str(e.id) == body["employee"]["id"]
        ),
    )
    assert clash.status_code == 409


def test_staff_books_only_into_own_calendar(client: TestClient, shop: dict):
    customer = walk_in(client, shop)
    own = book_for(client, shop, "staff", customer["id"], at(10))  # defaults to Anna
    assert own.status_code == 201 and own.json()["employee"]["id"] == str(shop["anna"].id)
    other = book_for(client, shop, "staff", customer["id"], at(11), employee=shop["ben"])
    assert other.status_code == 403


def test_staff_booking_skips_online_minimum_notice(client: TestClient, shop: dict):
    CLOCK["now"] = at(9, 50)  # 10 minutes before 10:00; online notice is 60 minutes
    customer = walk_in(client, shop)
    assert (
        book(client, shop, at(10), shop["anna"]).json()["error"]["code"] == "OUTSIDE_BOOKING_WINDOW"
    )
    assert book_for(client, shop, "admin", customer["id"], at(10), shop["anna"]).status_code == 201
    past = book_for(client, shop, "admin", customer["id"], at(9, 30), shop["ben"])
    assert past.status_code == 422 and past.json()["error"]["code"] == "OUTSIDE_BOOKING_WINDOW"


def test_staff_availability_offers_slots_inside_the_online_notice(client: TestClient, shop: dict):
    CLOCK["now"] = at(9, 50)  # online notice is 60 minutes
    params = {"service_id": str(shop["service"].id), "date_from": "2026-12-07", "days": 1}
    biz = shop["business"].id

    def starts(url: str, who: str | None = None) -> list[str]:
        headers = auth_headers(shop[who]) if who else {}
        response = client.get(url, params=params, headers=headers)
        assert response.status_code == 200, response.text
        return [s["start_at"] for s in response.json()["slots"]]

    public = starts(f"/api/v1/public/businesses/{biz}/availability")
    staff = starts(f"/api/v1/businesses/{biz}/availability", "staff")
    ten = at(10).isoformat().replace("+00:00", "Z")
    assert ten not in public and ten in staff  # walk-in slot only for staff
    assert all(s >= at(9, 50).isoformat().replace("+00:00", "Z") for s in staff)  # nothing past
    assert set(public) <= set(staff)
    for who, code in (("outsider", 403), (None, 401)):
        headers = auth_headers(shop[who]) if who else {}
        response = client.get(
            f"/api/v1/businesses/{biz}/availability", params=params, headers=headers
        )
        assert response.status_code == code


def test_customer_of_another_business_is_404(client: TestClient, shop: dict):
    response = book_for(client, shop, "admin", str(uuid.uuid4()), at(10))
    assert response.status_code == 404


def test_on_behalf_idempotency(client: TestClient, shop: dict):
    customer = walk_in(client, shop)
    first = book_for(client, shop, "admin", customer["id"], at(10), shop["ben"], key="desk-1")
    replay = book_for(client, shop, "admin", customer["id"], at(10), shop["ben"], key="desk-1")
    assert replay.headers["Idempotent-Replayed"] == "true"
    assert replay.json()["id"] == first.json()["id"]


def test_walk_in_is_linked_when_they_register_and_book(
    client: TestClient, db_session: Session, shop: dict
):
    shop["customer"].email = "cara@example.com"
    db_session.commit()
    walk_in_record = walk_in(client, shop, full_name="Cara", email="cara@example.com")
    online = book(client, shop, at(14), shop["ben"]).json()
    assert online["customer"]["id"] == walk_in_record["id"]
