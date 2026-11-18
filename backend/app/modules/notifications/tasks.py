import logging
import uuid

from app.core.database import SessionLocal
from app.core.email import get_sender
from app.modules.notifications import service
from app.worker.celery_app import celery_app

log = logging.getLogger(__name__)


@celery_app.task(name="notifications.send")
def send_notification(notification_id: str) -> str:
    """Safe to run more than once: the row is claimed with SKIP LOCKED and status=PENDING.
    Failures are rescheduled in the row itself (backoff); the sweeper retries them."""
    with SessionLocal() as db:
        return service.deliver(db, uuid.UUID(notification_id), get_sender())


@celery_app.task(name="notifications.dispatch_pending")
def dispatch_pending_notifications() -> int:
    """Every minute: outbox relay for rows whose after-commit task was lost, and retries."""
    with SessionLocal() as db:
        ids = service.due_pending_ids(db)
    service.enqueue(ids)
    return len(ids)
