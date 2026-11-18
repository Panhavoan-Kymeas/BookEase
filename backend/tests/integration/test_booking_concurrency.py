"""Real concurrency: separate connections and real commits (not the per-test rollback session).

Both threads pass every application-level check (each sees a free slot); only the PostgreSQL
exclusion constraint can decide. Exactly one must win.
"""

import threading
from datetime import UTC, datetime, time
from decimal import Decimal

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from app.core import clock
from app.core.errors import ConflictError
from app.modules.appointments import service as appointments
from app.modules.appointments.schemas import AppointmentCreate
from app.modules.businesses.models import Business
from app.modules.employees.models import Employee, EmployeeService
from app.modules.idempotency.service import Replay
from app.modules.schedules.models import EmployeeWorkingHours
from app.modules.service_catalog.models import Service
from app.modules.users.models import User

START = datetime(2026, 12, 7, 10, 0, tzinfo=UTC)  # a Monday


@pytest.fixture
def committed_shop(engine: Engine, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(clock, "now", lambda: datetime(2026, 12, 1, tzinfo=UTC))
    with Session(engine, expire_on_commit=False) as db:
        business = Business(name="Race", slug="race-condition-test", timezone="UTC")
        db.add(business)
        db.flush()
        service = Service(
            business_id=business.id,
            name="Cut",
            duration_minutes=30,
            buffer_minutes=0,
            price=Decimal("10"),
        )
        employees = [Employee(business_id=business.id, display_name=n) for n in ("A", "B")]
        db.add_all([service, *employees])
        db.flush()
        for employee in employees:
            db.add(
                EmployeeService(
                    employee_id=employee.id, service_id=service.id, business_id=business.id
                )
            )
            db.add(
                EmployeeWorkingHours(
                    employee_id=employee.id, weekday=1, start_time=time(9), end_time=time(17)
                )
            )
        users = [
            User(email=f"racer{i}@example.com", password_hash="x", full_name=f"Racer {i}")
            for i in range(3)
        ]
        db.add_all(users)
        db.commit()
    yield business, service, employees, users
    with engine.begin() as conn:  # this data was really committed: remove it
        conn.execute(
            text(
                "TRUNCATE payments, notifications, idempotency_records, appointment_events, "
                "appointments, customers, "
                "employee_working_hours, employee_services, employees, services, "
                "businesses, users CASCADE"
            )
        )


def race(
    engine: Engine, users: list[User], data: AppointmentCreate, key: str | None = None
) -> list[str]:
    barrier = threading.Barrier(len(users))
    results: list[str] = []
    lock = threading.Lock()

    def attempt(user: User) -> None:
        with Session(engine, expire_on_commit=False) as db:
            barrier.wait()
            try:
                booked = appointments.book(db, user, data, key)
                if isinstance(booked, Replay):
                    outcome = f"replayed:{booked.body['employee']['name']}"
                else:
                    outcome = f"booked:{booked.employee.name}"
            except ConflictError as error:
                outcome = error.code
        with lock:
            results.append(outcome)

    threads = [threading.Thread(target=attempt, args=(u,)) for u in users]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    return sorted(results)


def test_concurrent_bookings_for_same_employee_exactly_one_wins(engine: Engine, committed_shop):
    business, service, employees, users = committed_shop
    data = AppointmentCreate(
        business_id=business.id, service_id=service.id, start_at=START, employee_id=employees[0].id
    )
    assert race(engine, users[:2], data) == ["SLOT_UNAVAILABLE", "booked:A"]


def test_concurrent_auto_assignment_uses_each_free_employee_once(engine: Engine, committed_shop):
    business, service, _, users = committed_shop
    data = AppointmentCreate(business_id=business.id, service_id=service.id, start_at=START)
    results = race(engine, users, data)  # 3 customers, 2 employees
    assert results.count("SLOT_UNAVAILABLE") == 1
    assert sorted(r for r in results if r.startswith("booked")) == ["booked:A", "booked:B"]


def test_concurrent_duplicate_idempotency_key_creates_one_appointment(
    engine: Engine, committed_shop
):
    """A double click: the same user sends the same request twice at the same time."""
    business, service, _, users = committed_shop
    data = AppointmentCreate(business_id=business.id, service_id=service.id, start_at=START)
    results = race(engine, [users[0], users[0]], data, key="double-click")
    assert len(results) == 2
    booked = [r for r in results if r.startswith("booked")]
    replayed = [r for r in results if r.startswith("replayed")]
    assert len(booked) == 1 and len(replayed) == 1
    assert booked[0].split(":")[1] == replayed[0].split(":")[1]  # same appointment
    with Session(engine) as db:
        assert db.scalar(text("SELECT count(*) FROM appointments")) == 1


def test_concurrent_payments_for_one_appointment_charge_once(engine: Engine, committed_shop):
    """Two simultaneous pay requests (e.g. two devices): exactly one SUCCEEDED payment."""
    from app.modules.payments import service as payments
    from app.modules.payments.schemas import PaymentCreate

    business, service, employees, users = committed_shop
    data = AppointmentCreate(
        business_id=business.id, service_id=service.id, start_at=START, employee_id=employees[0].id
    )
    with Session(engine, expire_on_commit=False) as db:
        appointment = appointments.book(db, users[0], data)
    request = PaymentCreate(appointment_id=appointment.id, card_token="tok_success")
    barrier = threading.Barrier(2)
    results: list[str] = []

    def attempt() -> None:
        with Session(engine, expire_on_commit=False) as db:
            barrier.wait()
            try:
                payments.pay(db, users[0], request)
                outcome = "paid"
            except ConflictError as error:
                outcome = error.code
        results.append(outcome)

    threads = [threading.Thread(target=attempt) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    assert sorted(results) == ["ALREADY_PAID", "paid"]
    with Session(engine) as db:
        assert db.scalar(text("SELECT count(*) FROM payments WHERE status = 'SUCCEEDED'")) == 1
