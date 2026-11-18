from datetime import UTC, date, datetime, time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core import clock
from app.modules.schedules.models import (
    AvailabilityException,
    EmployeeBreak,
    EmployeeWorkingHours,
    ExceptionKind,
)
from tests.factories import assign, make_business, make_employee, make_service

MONDAY = date(2026, 12, 7)
NOW = datetime(2026, 12, 1, 0, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def frozen_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(clock, "now", lambda: NOW)


@pytest.fixture
def setup(db_session: Session):
    business = make_business(db_session, timezone="Asia/Phnom_Penh", slot_interval_minutes=30)
    service = make_service(db_session, business, duration_minutes=60, buffer_minutes=0)
    anna = make_employee(db_session, business, display_name="Anna")
    ben = make_employee(db_session, business, display_name="Ben")
    assign(db_session, anna, service)
    assign(db_session, ben, service)
    db_session.add_all(
        [
            EmployeeWorkingHours(
                employee_id=anna.id, weekday=1, start_time=time(9), end_time=time(12)
            ),
            EmployeeBreak(employee_id=anna.id, weekday=1, start_time=time(10), end_time=time(11)),
            EmployeeWorkingHours(
                employee_id=ben.id, weekday=1, start_time=time(11), end_time=time(13)
            ),
        ]
    )
    db_session.commit()
    return business, service, anna, ben


def url(business) -> str:
    return f"/api/v1/public/businesses/{business.id}/availability"


def local_starts(body: dict) -> list[str]:
    # Asia/Phnom_Penh is UTC+7 with no DST: shift for readable assertions.
    return [
        f"{(datetime.fromisoformat(s['start_at']).hour + 7) % 24:02d}:"
        f"{datetime.fromisoformat(s['start_at']).minute:02d}"
        for s in body["slots"]
    ]


def test_slots_combine_employees_hours_and_breaks(client: TestClient, setup):
    business, service, anna, ben = setup
    response = client.get(
        url(business),
        params={"service_id": str(service.id), "date_from": MONDAY.isoformat(), "days": 1},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["timezone"] == "Asia/Phnom_Penh"
    # Anna: 09:00 (10-11 break), 11:00. Ben: 11:00, 11:30, 12:00.
    assert local_starts(body) == ["09:00", "11:00", "11:30", "12:00"]
    by_start = {s["start_at"]: set(s["employee_ids"]) for s in body["slots"]}
    assert {str(anna.id), str(ben.id)} in by_start.values()  # 11:00 offered by both


def test_specific_employee_and_eligibility(client: TestClient, db_session: Session, setup):
    business, service, anna, _ = setup
    params = {"service_id": str(service.id), "date_from": MONDAY.isoformat(), "days": 1}
    body = client.get(url(business), params={**params, "employee_id": str(anna.id)}).json()
    assert local_starts(body) == ["09:00", "11:00"]
    outsider = make_employee(db_session, business, display_name="Not trained")
    response = client.get(url(business), params={**params, "employee_id": str(outsider.id)})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "EMPLOYEE_NOT_ELIGIBLE"


def test_business_holiday_removes_all_slots(client: TestClient, db_session: Session, setup):
    business, service, *_ = setup
    db_session.add(
        AvailabilityException(
            business_id=business.id,
            kind=ExceptionKind.UNAVAILABLE,
            start_date=MONDAY,
            end_date=MONDAY,
        )
    )
    db_session.commit()
    body = client.get(
        url(business),
        params={"service_id": str(service.id), "date_from": MONDAY.isoformat(), "days": 1},
    ).json()
    assert body["slots"] == []


def test_booking_window_is_enforced(client: TestClient, setup, monkeypatch: pytest.MonkeyPatch):
    business, service, *_ = setup
    # 09:30 local on Monday = 02:30 UTC; minimum notice is 60 minutes -> first slot 11:00.
    monkeypatch.setattr(clock, "now", lambda: datetime(2026, 12, 7, 2, 30, tzinfo=UTC))
    body = client.get(
        url(business),
        params={"service_id": str(service.id), "date_from": MONDAY.isoformat(), "days": 1},
    ).json()
    assert local_starts(body)[0] == "11:00"
    far = client.get(
        url(business), params={"service_id": str(service.id), "date_from": "2027-06-07", "days": 1}
    ).json()
    assert far["slots"] == []  # beyond booking_max_advance_days


def test_inactive_service_and_unknown_business_are_404(
    client: TestClient, db_session: Session, setup
):
    business, *_ = setup
    hidden = make_service(db_session, business, is_active=False)
    assert client.get(url(business), params={"service_id": str(hidden.id)}).status_code == 404
    other = make_business(db_session)
    other_service = make_service(db_session, other)
    assert (
        client.get(url(business), params={"service_id": str(other_service.id)}).status_code == 404
    )


def test_availability_query_count_is_constant(
    client: TestClient, db_session: Session, setup, count_queries
):
    business, service, *_ = setup
    params = {"service_id": str(service.id), "date_from": MONDAY.isoformat(), "days": 7}
    with count_queries() as few:
        client.get(url(business), params=params)
    for i in range(5):
        extra = make_employee(db_session, business, display_name=f"Extra {i}")
        assign(db_session, extra, service)
        db_session.add(
            EmployeeWorkingHours(
                employee_id=extra.id, weekday=1, start_time=time(9), end_time=time(17)
            )
        )
    db_session.commit()
    with count_queries() as many:
        client.get(url(business), params=params)
    assert many.count == few.count
