from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import clock
from app.modules.appointments.models import Appointment, AppointmentStatus
from app.modules.customers.models import Customer
from tests.booking import NOW, at, book
from tests.factories import auth_headers, make_business, make_employee, make_user


@pytest.fixture(autouse=True)
def frozen_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(clock, "now", lambda: NOW)


# --- Booking -----------------------------------------------------------------------------------


def test_book_specific_employee(client: TestClient, db_session: Session, shop: dict):
    response = book(client, shop, at(10), shop["anna"])
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "CONFIRMED" and body["price"] == "20.00"
    assert body["employee"]["name"] == "Anna" and body["customer"]["name"] == "Cara Customer"
    assert body["end_at"].startswith("2026-12-07T10:30")
    customer = db_session.scalar(select(Customer).where(Customer.user_id == shop["customer"].id))
    assert customer.business_id == shop["business"].id
    events = client.get(
        f"/api/v1/appointments/{body['id']}/events", headers=auth_headers(shop["customer"])
    ).json()
    assert [e["event_type"] for e in events] == ["CREATED"]


def test_double_booking_is_rejected(client: TestClient, db_session: Session, shop: dict):
    assert book(client, shop, at(10), shop["anna"]).status_code == 201
    other = make_user(db_session)
    response = book(client, shop, at(10), shop["anna"], user=other)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "SLOT_UNAVAILABLE"


def test_buffer_blocks_next_slot_but_back_to_back_after_buffer_is_fine(
    client: TestClient, db_session: Session, shop: dict
):
    assert book(client, shop, at(10), shop["anna"]).status_code == 201  # blocks 10:00-10:45
    second = make_user(db_session)
    assert book(client, shop, at(10, 30), shop["anna"], user=second).status_code == 409
    assert book(client, shop, at(11), shop["anna"], user=second).status_code == 201


def test_auto_assignment_spreads_then_conflicts(
    client: TestClient, db_session: Session, shop: dict
):
    first = book(client, shop, at(10)).json()
    second = book(client, shop, at(10), user=make_user(db_session)).json()
    assert {first["employee"]["name"], second["employee"]["name"]} == {"Anna", "Ben"}
    third = book(client, shop, at(10), user=make_user(db_session))
    assert third.status_code == 409


@pytest.mark.parametrize(
    ("start", "code"),
    [
        (at(12, 0), "OUTSIDE_WORKING_HOURS"),  # Anna's break
        (at(16, 45), "INVALID_START_TIME"),  # not on the 30-minute grid
        (at(16, 30), "OUTSIDE_WORKING_HOURS"),  # 16:30 + 30 + 15 buffer > 17:00
        (at(10, day=8), "OUTSIDE_WORKING_HOURS"),  # Tuesday: no hours
    ],
)
def test_booking_validation(client: TestClient, shop: dict, start: datetime, code: str):
    response = book(client, shop, start, shop["anna"])
    assert response.status_code == 422 and response.json()["error"]["code"] == code


def test_booking_window_and_eligibility(
    client: TestClient, db_session: Session, shop: dict, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(clock, "now", lambda: at(9, 30))
    too_soon = book(client, shop, at(10), shop["anna"])  # min notice is 60 minutes
    assert too_soon.json()["error"]["code"] == "OUTSIDE_BOOKING_WINDOW"
    untrained = make_employee(db_session, shop["business"], display_name="New")
    response = book(client, shop, at(14), untrained)
    assert response.json()["error"]["code"] == "EMPLOYEE_NOT_ELIGIBLE"


def test_availability_excludes_booked_and_buffer_time(client: TestClient, shop: dict):
    book(client, shop, at(10), shop["anna"])
    slots = client.get(
        f"/api/v1/public/businesses/{shop['business'].id}/availability",
        params={
            "service_id": str(shop["service"].id),
            "employee_id": str(shop["anna"].id),
            "date_from": "2026-12-07",
            "days": 1,
        },
    ).json()["slots"]
    starts = {s["start_at"][11:16] for s in slots}
    assert "10:00" not in starts and "10:30" not in starts and "11:00" in starts
    assert "09:30" not in starts  # 09:30 + 30 + 15 would run into 10:00


def test_database_constraint_rejects_overlap_directly(db_session: Session, shop: dict):
    """The guarantee holds even if application checks are bypassed."""
    customer = Customer(business_id=shop["business"].id, full_name="X")
    db_session.add(customer)
    db_session.commit()

    def row(start: datetime, status=AppointmentStatus.CONFIRMED) -> Appointment:
        return Appointment(
            business_id=shop["business"].id,
            employee_id=shop["anna"].id,
            service_id=shop["service"].id,
            customer_id=customer.id,
            start_at=start,
            end_at=start + timedelta(minutes=30),
            blocked_until=start + timedelta(minutes=45),
            status=status,
            price=0,
            currency="USD",
        )

    db_session.add(row(at(10)))
    db_session.commit()
    db_session.add(row(at(10), AppointmentStatus.CANCELLED))  # inactive rows don't block
    db_session.commit()
    with pytest.raises(IntegrityError) as error, db_session.begin_nested():
        db_session.add(row(at(10, 40)))
    assert error.value.orig.sqlstate == "23P01"


# --- Access, transitions, cancellation, rescheduling -----------------------------------------


def test_visibility(client: TestClient, db_session: Session, shop: dict):
    appointment = book(client, shop, at(14), shop["ben"]).json()
    url = f"/api/v1/appointments/{appointment['id']}"
    for user, expected in (
        (shop["customer"], 200),
        (shop["staff"], 200),
        (shop["owner"], 200),
        (shop["outsider"], 404),
    ):
        assert client.get(url, headers=auth_headers(user)).status_code == expected
    mine = client.get("/api/v1/appointments", headers=auth_headers(shop["customer"])).json()
    assert mine["total"] == 1
    listed = client.get(
        f"/api/v1/businesses/{shop['business'].id}/appointments",
        headers=auth_headers(shop["staff"]),
    ).json()
    assert listed["total"] == 1
    assert (
        client.get(
            f"/api/v1/businesses/{shop['business'].id}/appointments",
            headers=auth_headers(shop["outsider"]),
        ).status_code
        == 403
    )


def test_status_transitions(
    client: TestClient, db_session: Session, shop: dict, monkeypatch: pytest.MonkeyPatch
):
    shop["business"].auto_confirm_bookings = False
    db_session.commit()
    appointment = book(client, shop, at(10), shop["anna"]).json()
    assert appointment["status"] == "PENDING"
    url = f"/api/v1/appointments/{appointment['id']}/status"

    # Ben's appointments are not Anna's (staff) to manage; the customer can't confirm either.
    other = book(client, shop, at(10), shop["ben"], user=make_user(db_session)).json()
    assert (
        client.patch(
            f"/api/v1/appointments/{other['id']}/status",
            json={"status": "CONFIRMED"},
            headers=auth_headers(shop["staff"]),
        ).status_code
        == 403
    )
    assert (
        client.patch(
            url, json={"status": "CONFIRMED"}, headers=auth_headers(shop["customer"])
        ).status_code
        == 403
    )

    staff = auth_headers(shop["staff"])
    assert client.patch(url, json={"status": "COMPLETED"}, headers=staff).status_code == 409
    assert (
        client.patch(url, json={"status": "CONFIRMED"}, headers=staff).json()["status"]
        == "CONFIRMED"
    )
    early = client.patch(url, json={"status": "COMPLETED"}, headers=staff)
    assert early.json()["error"]["code"] == "APPOINTMENT_NOT_STARTED"
    monkeypatch.setattr(clock, "now", lambda: at(10, 35))
    assert (
        client.patch(url, json={"status": "COMPLETED"}, headers=staff).json()["status"]
        == "COMPLETED"
    )
    assert client.patch(url, json={"status": "NO_SHOW"}, headers=staff).status_code == 409


def test_customer_cancel_frees_slot_and_respects_notice(
    client: TestClient, db_session: Session, shop: dict, monkeypatch: pytest.MonkeyPatch
):
    appointment = book(client, shop, at(10), shop["anna"]).json()
    url = f"/api/v1/appointments/{appointment['id']}/cancel"
    cancelled = client.patch(url, json={"reason": "Sick"}, headers=auth_headers(shop["customer"]))
    assert cancelled.json()["status"] == "CANCELLED"
    assert cancelled.json()["cancelled_by"] == "CUSTOMER"
    assert client.patch(url, json={}, headers=auth_headers(shop["customer"])).status_code == 409
    assert book(client, shop, at(10), shop["anna"], user=make_user(db_session)).status_code == 201

    late = book(client, shop, at(14), shop["anna"]).json()
    monkeypatch.setattr(clock, "now", lambda: at(13))  # notice is 120 minutes
    response = client.patch(
        f"/api/v1/appointments/{late['id']}/cancel", json={}, headers=auth_headers(shop["customer"])
    )
    assert response.json()["error"]["code"] == "CANCELLATION_WINDOW_PASSED"
    by_business = client.patch(
        f"/api/v1/appointments/{late['id']}/cancel", json={}, headers=auth_headers(shop["admin"])
    )
    assert by_business.json()["cancelled_by"] == "BUSINESS"


def test_reschedule(client: TestClient, db_session: Session, shop: dict):
    appointment = book(client, shop, at(10), shop["anna"]).json()
    blocker = book(client, shop, at(15), shop["anna"], user=make_user(db_session)).json()
    url = f"/api/v1/appointments/{appointment['id']}/reschedule"
    customer = auth_headers(shop["customer"])

    conflict = client.patch(url, json={"start_at": blocker["start_at"]}, headers=customer)
    assert conflict.status_code == 409
    moved = client.patch(url, json={"start_at": at(11).isoformat()}, headers=customer).json()
    assert moved["start_at"].startswith("2026-12-07T11:00")
    # Moving within its own previous range is fine (the row doesn't conflict with itself).
    moved = client.patch(url, json={"start_at": at(10, 30).isoformat()}, headers=customer)
    assert moved.status_code == 200
    to_ben = client.patch(
        url,
        json={"start_at": at(15).isoformat(), "employee_id": str(shop["ben"].id)},
        headers=customer,
    )
    assert to_ben.json()["employee"]["name"] == "Ben"
    events = client.get(f"/api/v1/appointments/{appointment['id']}/events", headers=customer)
    assert [e["event_type"] for e in events.json()] == [
        "CREATED",
        "RESCHEDULED",
        "RESCHEDULED",
        "RESCHEDULED",
    ]


def test_customers_are_business_scoped(client: TestClient, db_session: Session, shop: dict):
    book(client, shop, at(10), shop["anna"])
    url = f"/api/v1/businesses/{shop['business'].id}/customers"
    page = client.get(url, params={"q": "cara"}, headers=auth_headers(shop["staff"])).json()
    assert page["total"] == 1
    customer_id = page["items"][0]["id"]
    updated = client.patch(
        f"{url}/{customer_id}", json={"notes": "Prefers Anna"}, headers=auth_headers(shop["staff"])
    )
    assert updated.json()["notes"] == "Prefers Anna"
    history = client.get(f"{url}/{customer_id}/appointments", headers=auth_headers(shop["staff"]))
    assert history.json()["total"] == 1
    assert (
        client.get(f"{url}/{customer_id}", headers=auth_headers(shop["outsider"])).status_code
        == 403
    )


def test_my_appointments_query_count_is_constant(
    client: TestClient, db_session: Session, shop: dict, count_queries
):
    book(client, shop, at(9), shop["anna"])
    headers = auth_headers(shop["customer"])
    with count_queries() as one:
        client.get("/api/v1/appointments", headers=headers)
    for hour in (10, 11, 13, 14):
        book(client, shop, at(hour), shop["anna"])
    with count_queries() as five:
        assert client.get("/api/v1/appointments", headers=headers).json()["total"] == 5
    assert five.count == one.count


# --- Idempotency -------------------------------------------------------------------------------


def test_retry_with_same_key_replays_without_second_booking(
    client: TestClient, db_session: Session, shop: dict
):
    first = book(client, shop, at(10), shop["anna"], key="retry-1")
    again = book(client, shop, at(10), shop["anna"], key="retry-1")
    assert first.status_code == again.status_code == 201
    assert again.headers["Idempotent-Replayed"] == "true"
    assert again.json()["id"] == first.json()["id"]
    assert first.headers.get("Idempotent-Replayed") is None
    count = db_session.scalar(select(func.count()).select_from(Appointment))
    assert count == 1


def test_same_key_different_request_is_rejected(client: TestClient, shop: dict):
    assert book(client, shop, at(10), shop["anna"], key="k").status_code == 201
    reused = book(client, shop, at(11), shop["anna"], key="k")
    assert reused.status_code == 422
    assert reused.json()["error"]["code"] == "IDEMPOTENCY_KEY_REUSED"


def test_keys_are_scoped_per_user(client: TestClient, db_session: Session, shop: dict):
    assert book(client, shop, at(10), shop["anna"], key="shared").status_code == 201
    other = book(client, shop, at(11), shop["anna"], user=make_user(db_session), key="shared")
    assert other.status_code == 201 and other.headers.get("Idempotent-Replayed") is None


def test_failed_request_does_not_consume_key(client: TestClient, db_session: Session, shop: dict):
    assert book(client, shop, at(10), shop["anna"], user=make_user(db_session)).status_code == 201
    failed = book(client, shop, at(10), shop["anna"], key="after-failure")
    assert failed.status_code == 409
    retry = book(client, shop, at(11), shop["anna"], key="after-failure")
    assert retry.status_code == 201  # recomputed, not a replay of the 409


def test_idempotency_key_header_is_required(client: TestClient, shop: dict):
    body = {
        "business_id": str(shop["business"].id),
        "service_id": str(shop["service"].id),
        "start_at": at(10).isoformat(),
    }
    response = client.post(
        "/api/v1/appointments", json=body, headers=auth_headers(shop["customer"])
    )
    assert response.status_code == 422


def test_deactivation_reports_future_active_appointments(client: TestClient, shop: dict):
    book(client, shop, at(10), shop["anna"])
    cancelled = book(client, shop, at(14), shop["anna"]).json()
    client.patch(
        f"/api/v1/appointments/{cancelled['id']}/cancel",
        json={},
        headers=auth_headers(shop["customer"]),
    )
    response = client.patch(
        f"/api/v1/businesses/{shop['business'].id}/employees/{shop['anna'].id}",
        json={"is_active": False},
        headers=auth_headers(shop["admin"]),
    )
    assert response.status_code == 200
    assert response.json()["active_future_appointments"] == 1


def test_effective_schedule(client: TestClient, db_session: Session, shop: dict):
    book(client, shop, at(10), shop["anna"])  # busy 10:00-10:45 (incl. buffer)
    url = f"/api/v1/businesses/{shop['business'].id}/employees/{shop['anna'].id}/schedule"
    params = {"date_from": "2026-12-07", "date_to": "2026-12-08"}
    days = client.get(url, params=params, headers=auth_headers(shop["staff"])).json()
    monday, tuesday = days
    assert [(i["start_at"][11:16], i["end_at"][11:16]) for i in monday["working"]] == [
        ("09:00", "12:00"),
        ("13:00", "17:00"),
    ]
    assert [(i["start_at"][11:16], i["end_at"][11:16]) for i in monday["busy"]] == [
        ("10:00", "10:45")
    ]
    assert [i["start_at"][11:16] for i in monday["free"]] == ["09:00", "10:45", "13:00"]
    assert tuesday["working"] == [] and tuesday["free"] == []
    too_long = client.get(
        url,
        params={"date_from": "2026-12-01", "date_to": "2027-02-01"},
        headers=auth_headers(shop["staff"]),
    )
    assert too_long.status_code == 422
    assert client.get(url, params=params, headers=auth_headers(shop["outsider"])).status_code == 403


# --- Scenario gaps from docs/TESTING.md §3 ------------------------------------------------------


def test_booking_on_business_holiday_and_employee_day_off(
    client: TestClient, db_session: Session, shop: dict
):
    from datetime import date

    from app.modules.schedules.models import AvailabilityException, ExceptionKind

    business = shop["business"]
    monday = date(2026, 12, 7)
    db_session.add(
        AvailabilityException(
            business_id=business.id,
            employee_id=shop["anna"].id,
            kind=ExceptionKind.UNAVAILABLE,
            start_date=monday,
            end_date=monday,
        )
    )
    db_session.commit()
    day_off = book(client, shop, at(10), shop["anna"])
    assert day_off.status_code == 422 and day_off.json()["error"]["code"] == "OUTSIDE_WORKING_HOURS"
    assert book(client, shop, at(10), shop["ben"]).status_code == 201  # Ben still works

    db_session.add(
        AvailabilityException(
            business_id=business.id,
            employee_id=None,  # whole business closed
            kind=ExceptionKind.UNAVAILABLE,
            start_date=date(2026, 12, 14),
            end_date=date(2026, 12, 14),
        )
    )
    db_session.commit()
    holiday = book(client, shop, at(10, day=14), user=make_user(db_session))  # automatic
    assert holiday.status_code == 409 and holiday.json()["error"]["code"] == "SLOT_UNAVAILABLE"
    specific = book(client, shop, at(10, day=14), shop["ben"], user=make_user(db_session))
    assert specific.json()["error"]["code"] == "OUTSIDE_WORKING_HOURS"


def test_booking_inactive_service_or_employee(client: TestClient, db_session: Session, shop: dict):
    shop["ben"].is_active = False
    db_session.commit()
    inactive_employee = book(client, shop, at(10), shop["ben"])
    assert inactive_employee.json()["error"]["code"] == "EMPLOYEE_NOT_ELIGIBLE"
    shop["service"].is_active = False
    db_session.commit()
    assert book(client, shop, at(10), shop["anna"]).status_code == 404


def test_owner_of_another_business_cannot_touch_appointment(
    client: TestClient, db_session: Session, shop: dict
):
    """Tenancy: being an OWNER elsewhere grants nothing here — every route answers 404/403."""
    other_owner = make_user(db_session)
    make_business(db_session, owner=other_owner)
    appointment = book(client, shop, at(10), shop["anna"]).json()
    headers = auth_headers(other_owner)
    base = f"/api/v1/appointments/{appointment['id']}"
    assert client.get(base, headers=headers).status_code == 404
    assert client.get(f"{base}/events", headers=headers).status_code == 404
    assert client.patch(f"{base}/cancel", json={}, headers=headers).status_code == 404
    assert (
        client.patch(f"{base}/status", json={"status": "CONFIRMED"}, headers=headers).status_code
        == 404
    )
    assert (
        client.patch(
            f"{base}/reschedule", json={"start_at": at(11).isoformat()}, headers=headers
        ).status_code
        == 404
    )
    business_url = f"/api/v1/businesses/{shop['business'].id}/appointments"
    assert client.get(business_url, headers=headers).status_code == 403
    pay = client.post(
        "/api/v1/payments",
        json={"appointment_id": appointment["id"], "card_token": "tok_success"},
        headers=headers,
    )
    assert pay.status_code == 404
    # The appointment is untouched.
    after = client.get(base, headers=auth_headers(shop["customer"])).json()
    assert (after["status"], after["start_at"]) == (appointment["status"], appointment["start_at"])
