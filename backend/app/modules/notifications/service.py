"""Transactional outbox for notifications — docs/BUSINESS_LOGIC.md §12.

- `queue()` inserts the row inside the caller's transaction (`ON CONFLICT (dedupe_key) DO NOTHING`)
  and schedules a Celery enqueue that runs only **after commit**.
- `deliver()` claims a due PENDING row with `FOR UPDATE SKIP LOCKED`, sends it and marks it SENT.
  Failures move `scheduled_for` forward with exponential backoff; the per-minute sweeper retries
  them, and after MAX_ATTEMPTS the row becomes FAILED. Delivery is at-least-once.
"""

import logging
import uuid
from datetime import datetime, timedelta

from sqlalchemy import event, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core import clock
from app.core.config import get_settings
from app.core.email import EmailSender
from app.modules.notifications.models import Notification, NotificationStatus, NotificationType
from app.modules.notifications.templates import render

log = logging.getLogger(__name__)

MAX_ATTEMPTS = 5
BASE_BACKOFF = timedelta(minutes=1)
SWEEP_GRACE = timedelta(minutes=1)  # leave fresh rows to their after-commit task
_TO_ENQUEUE = "notifications_to_enqueue"


def queue(
    db: Session,
    *,
    business_id: uuid.UUID,
    type_: NotificationType,
    recipient: str,
    payload: dict[str, str],
    dedupe_key: str,
    appointment_id: uuid.UUID | None = None,
    scheduled_for: datetime | None = None,
) -> uuid.UUID | None:
    """Insert a notification in the current transaction. Returns None if it already existed."""
    when = scheduled_for or clock.now()
    notification_id = db.scalar(
        insert(Notification)
        .values(
            business_id=business_id,
            appointment_id=appointment_id,
            type=type_,
            recipient=recipient,
            payload=payload,
            dedupe_key=dedupe_key,
            scheduled_for=when,
        )
        .on_conflict_do_nothing(index_elements=["dedupe_key"])
        .returning(Notification.id)
    )
    if notification_id is not None and when <= clock.now():
        db.info.setdefault(_TO_ENQUEUE, []).append(notification_id)
    return notification_id


def enqueue(notification_ids: list[uuid.UUID]) -> None:
    """Hand ids to Celery. If the broker is down the sweeper will pick the rows up later."""
    if not get_settings().notifications_dispatch_enabled:
        return
    from app.modules.notifications.tasks import send_notification

    for notification_id in notification_ids:
        try:
            send_notification.delay(str(notification_id))
        except Exception:  # broker unavailable: the outbox row is safe, the sweeper retries
            log.warning(
                "notification.enqueue_failed", extra={"notification_id": str(notification_id)}
            )


@event.listens_for(Session, "after_commit")
def _enqueue_after_commit(session: Session) -> None:
    ids = session.info.pop(_TO_ENQUEUE, [])
    if ids:
        enqueue(ids)


@event.listens_for(Session, "after_rollback")
def _discard_on_rollback(session: Session) -> None:
    session.info.pop(_TO_ENQUEUE, None)


def _sanitize(error: Exception) -> str:
    # Class name + message only (no tracebacks, no payload contents).
    return f"{type(error).__name__}: {error}"[:500]


def deliver(db: Session, notification_id: uuid.UUID, sender: EmailSender) -> str:
    """Returns 'sent', 'retry', 'failed' or 'skipped' (already handled, locked or not due)."""
    now = clock.now()
    notification = db.scalar(
        select(Notification)
        .where(
            Notification.id == notification_id,
            Notification.status == NotificationStatus.PENDING,
            Notification.scheduled_for <= now,
        )
        .with_for_update(skip_locked=True)
    )
    if notification is None:
        db.rollback()
        return "skipped"
    subject, body = render(notification.type, notification.payload)
    notification.attempts += 1
    try:
        sender(
            to=notification.recipient, subject=subject, body=body, message_id=str(notification.id)
        )
    except Exception as error:
        notification.last_error = _sanitize(error)
        if notification.attempts >= MAX_ATTEMPTS:
            notification.status = NotificationStatus.FAILED
            outcome = "failed"
        else:
            notification.scheduled_for = now + BASE_BACKOFF * 2 ** (notification.attempts - 1)
            outcome = "retry"
        db.commit()
        log.warning(
            "notification.send_failed",
            extra={
                "notification_id": str(notification_id),
                "attempts": notification.attempts,
                "outcome": outcome,
            },
        )
        return outcome
    notification.status = NotificationStatus.SENT
    notification.sent_at = now
    notification.last_error = None
    if notification.type is NotificationType.INVITATION:
        # The accept link contains the one-time invitation token: don't keep it at rest.
        notification.payload = {**notification.payload, "url": "[removed after sending]"}
    db.commit()
    log.info("notification.sent", extra={"notification_id": str(notification_id)})
    return "sent"


def due_pending_ids(db: Session, limit: int = 500) -> list[uuid.UUID]:
    """PENDING rows that are due and old enough that their after-commit task should have run."""
    now = clock.now()
    return list(
        db.scalars(
            select(Notification.id)
            .where(
                Notification.status == NotificationStatus.PENDING,
                Notification.scheduled_for <= now,
                Notification.created_at <= now - SWEEP_GRACE,
            )
            .order_by(Notification.scheduled_for)
            .limit(limit)
        )
    )
