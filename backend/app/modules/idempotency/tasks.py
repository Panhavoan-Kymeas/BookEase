import logging

from app.core.database import SessionLocal
from app.modules.idempotency.service import delete_expired
from app.worker.celery_app import celery_app

log = logging.getLogger(__name__)


@celery_app.task(name="idempotency.cleanup_expired")
def cleanup_expired_idempotency_records() -> int:
    """Hourly. Safe to run twice: it only deletes rows that are already expired."""
    with SessionLocal() as db:
        deleted = delete_expired(db)
    log.info("idempotency.cleanup", extra={"deleted": deleted})
    return deleted
