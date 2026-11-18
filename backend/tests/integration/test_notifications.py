from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session

from app.core import clock
from app.core.config import get_settings
from app.modules.appointments import service as appointments
from app.modules.appointments.models import Appointment, AppointmentEvent, AppointmentStatus
from app.modules.notifications import service as notifications
from app.modules.notifications.models import Notification, NotificationStatus, NotificationType
from tests.booking import NOW, at, book
from tests.factories import auth_headers, make_business

T = NotificationType


@pytest.fixture(autouse=True)
def frozen_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(clock, "now", lambda: NOW)


class FakeSender:
    def __init__(self, fail_with: Exception | None = None) -> None:
        self.sent: list[dict] = []
        self.fail_with = fail_with

    def __call__(self, **message: str) -> None:
        if self.fail_with:
            raise self.fail_with
        self.sent.append(message)


def rows(db: Session, type_: NotificationType | None = None) -> list[Notification]:
    stmt = select(Notification).order_by(Notification.created_at)
    if type_ is not None:
        stmt = stmt.where(Notification.type == type_)
    return list(db.scalars(stmt))


# --- Outbox rows are written with the change ---------------------------------------------------


def test_appointment_lifecycle_creates_notifications(
    client: TestClient, db_session: Session, shop: dict
):
    appointment = book(client, shop, at(10), shop["anna"]).json()
    customer = auth_headers(shop["customer"])
    client.patch(
        f"/api/v1/appointments/{appointment['id']}/reschedule",
        json={"start_at": at(11).isoformat()},
        headers=customer,
    )
    client.patch(
        f"/api/v1/appointments/{appointment['id']}/cancel",
        json={"reason": "Sick"},
        headers=customer,
    )

    created = rows(db_session)
    assert [n.type for n in created] == [T.BOOKING_CONFIRMATION, T.RESCHEDULE, T.CANCELLATION]
    assert {n.recipient for n in created} == {shop["customer"].email}
    assert all(n.status is NotificationStatus.PENDING for n in created)
    confirmation = created[0].payload
    assert confirmation["status_word"] == "Confirmed"
    assert confirmation["when"] == "Mon 07 Dec 2026, 10:00 (UTC)"
    assert "Sick" in created[2].payload["reason_line"]


def test_failed_booking_creates_no_notification(
    client: TestClient, db_session: Session, shop: dict
):
    book(client, shop, at(12), shop["anna"])  # Anna's lunch break -> 422
    assert rows(db_session) == []


def test_enqueue_happens_only_after_commit(
    client: TestClient, db_session: Session, shop: dict, monkeypatch: pytest.MonkeyPatch
):
    enqueued: list = []
    monkeypatch.setattr(notifications, "enqueue", lambda ids: enqueued.extend(ids))
    book(client, shop, at(10), shop["anna"])
    assert enqueued == [rows(db_session)[0].id]

    enqueued.clear()
    other = book(client, shop, at(10), shop["anna"], user=shop["admin"])  # conflict -> rollback
    assert other.status_code == 409 and enqueued == []


def test_dedupe_key_prevents_duplicates(db_session: Session):
    business = make_business(db_session)
    kwargs = {
        "business_id": business.id,
        "type_": T.REMINDER,
        "recipient": "a@example.com",
        "payload": {},
        "dedupe_key": "reminder:x",
    }
    assert notifications.queue(db_session, **kwargs) is not None
    assert notifications.queue(db_session, **kwargs) is None
    db_session.commit()
    assert len(rows(db_session)) == 1


# --- Delivery ---------------------------------------------------------------------------------


def test_deliver_sends_once(client: TestClient, db_session: Session, shop: dict):
    book(client, shop, at(10), shop["anna"])
    notification = rows(db_session)[0]
    sender = FakeSender()
    assert notifications.deliver(db_session, notification.id, sender) == "sent"
    assert notifications.deliver(db_session, notification.id, sender) == "skipped"
    assert len(sender.sent) == 1
    message = sender.sent[0]
    assert message["to"] == shop["customer"].email
    assert message["subject"].startswith("Confirmed:")
    assert "Mon 07 Dec 2026, 10:00 (UTC)" in message["body"]
    assert message["message_id"] == str(notification.id)
    db_session.refresh(notification)
    assert notification.status is NotificationStatus.SENT and notification.sent_at == NOW


def test_failures_back_off_then_fail(
    client: TestClient, db_session: Session, shop: dict, monkeypatch: pytest.MonkeyPatch
):
    book(client, shop, at(10), shop["anna"])
    notification = rows(db_session)[0]
    sender = FakeSender(fail_with=ConnectionRefusedError("smtp down"))
    now = NOW
    for attempt in range(1, notifications.MAX_ATTEMPTS + 1):
        outcome = notifications.deliver(db_session, notification.id, sender)
        db_session.refresh(notification)
        assert notification.attempts == attempt
        if attempt < notifications.MAX_ATTEMPTS:
            assert outcome == "retry"
            backoff = notifications.BASE_BACKOFF * 2 ** (attempt - 1)
            assert notification.scheduled_for == now + backoff
            # Not due yet: a duplicate task run is a no-op.
            assert notifications.deliver(db_session, notification.id, sender) == "skipped"
            now = notification.scheduled_for
            monkeypatch.setattr(clock, "now", lambda now=now: now)
        else:
            assert outcome == "failed"
    assert notification.status is NotificationStatus.FAILED
    assert notification.last_error == "ConnectionRefusedError: smtp down"


def test_sweeper_picks_due_rows_after_grace(
    client: TestClient, db_session: Session, shop: dict, monkeypatch: pytest.MonkeyPatch
):
    book(client, shop, at(10), shop["anna"])
    notification = rows(db_session)[0]
    # created_at comes from the database's real clock: align it with the frozen app clock.
    notification.created_at = created = NOW
    db_session.commit()
    monkeypatch.setattr(clock, "now", lambda: created + timedelta(seconds=30))
    assert notifications.due_pending_ids(db_session) == []  # its own task should handle it
    monkeypatch.setattr(clock, "now", lambda: created + timedelta(minutes=2))
    assert notifications.due_pending_ids(db_session) == [notification.id]


def test_invitation_email_contains_link_and_token_is_scrubbed(
    client: TestClient, db_session: Session, team: dict
):
    created = client.post(
        f"/api/v1/businesses/{team['business'].id}/invitations",
        json={"email": "new@example.com"},
        headers=auth_headers(team["owner"]),
    )
    token = created.json()["token"]
    notification = rows(db_session, T.INVITATION)[0]
    assert notification.recipient == "new@example.com"
    sender = FakeSender()
    assert notifications.deliver(db_session, notification.id, sender) == "sent"
    assert f"token={token}" in sender.sent[0]["body"]
    assert get_settings().frontend_url in sender.sent[0]["body"]
    db_session.refresh(notification)
    assert token not in str(notification.payload)


# --- Scheduled jobs ---------------------------------------------------------------------------


def test_reminders_are_created_once_and_again_after_reschedule(
    client: TestClient, db_session: Session, shop: dict, monkeypatch: pytest.MonkeyPatch
):
    appointment = book(client, shop, at(10), shop["anna"]).json()
    book(client, shop, at(15, day=8), shop["ben"], user=shop["admin"])  # outside the 24 h window
    monkeypatch.setattr(clock, "now", lambda: at(9, day=6))  # 25 h before -> too early
    assert appointments.queue_reminders(db_session) == 0
    monkeypatch.setattr(clock, "now", lambda: at(12, day=6))
    assert appointments.queue_reminders(db_session) == 1
    assert appointments.queue_reminders(db_session) == 0  # idempotent
    client.patch(
        f"/api/v1/appointments/{appointment['id']}/reschedule",
        json={"start_at": at(11).isoformat()},
        headers=auth_headers(shop["customer"]),
    )
    assert appointments.queue_reminders(db_session) == 1  # new time, new reminder
    assert len(rows(db_session, T.REMINDER)) == 2


def test_stale_pending_appointments_are_cancelled(
    client: TestClient, db_session: Session, shop: dict, monkeypatch: pytest.MonkeyPatch
):
    shop["business"].auto_confirm_bookings = False
    db_session.commit()
    pending = book(client, shop, at(10), shop["anna"]).json()
    shop["business"].auto_confirm_bookings = True
    db_session.commit()
    confirmed = book(client, shop, at(10), shop["ben"], user=shop["admin"]).json()

    assert appointments.expire_stale_pending(db_session) == 0  # not started yet
    monkeypatch.setattr(clock, "now", lambda: at(10, 5))
    assert appointments.expire_stale_pending(db_session) == 1
    assert appointments.expire_stale_pending(db_session) == 0  # idempotent

    expired = db_session.get(Appointment, pending["id"])
    assert expired.status is AppointmentStatus.CANCELLED
    assert expired.cancelled_by == "SYSTEM" and expired.cancellation_reason == "not_confirmed"
    assert db_session.get(Appointment, confirmed["id"]).status is AppointmentStatus.CONFIRMED
    event = db_session.scalar(
        select(AppointmentEvent).where(
            AppointmentEvent.appointment_id == expired.id,
            AppointmentEvent.event_type == "CANCELLED",
        )
    )
    assert event.actor_user_id is None
    assert len(rows(db_session, T.CANCELLATION)) == 1


# --- Concurrency: SKIP LOCKED -----------------------------------------------------------------


def test_locked_notification_is_skipped_by_a_concurrent_worker(engine: Engine):
    with Session(engine) as setup:
        business = make_business(setup)
        notification_id = notifications.queue(
            setup,
            business_id=business.id,
            type_=T.REMINDER,
            recipient="a@example.com",
            payload={
                "customer": "A",
                "business": "B",
                "service": "S",
                "employee": "E",
                "when": "w",
                "url": "u",
            },
            dedupe_key="reminder:skip-locked-test",
            scheduled_for=NOW - timedelta(minutes=5),
        )
        setup.commit()
    try:
        with Session(engine) as worker_a, Session(engine) as worker_b:
            worker_a.execute(
                text("SELECT 1 FROM notifications WHERE id = :id FOR UPDATE"),
                {"id": notification_id},
            )
            sender = FakeSender()
            assert notifications.deliver(worker_b, notification_id, sender) == "skipped"
            assert sender.sent == []
            worker_a.rollback()
            assert notifications.deliver(worker_b, notification_id, sender) == "sent"
    finally:
        with engine.begin() as conn:
            conn.execute(text("TRUNCATE notifications, businesses CASCADE"))
