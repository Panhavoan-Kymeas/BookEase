from app.core.database import SessionLocal
from app.modules.appointments import service
from app.worker.celery_app import celery_app


@celery_app.task(name="appointments.queue_reminders")
def queue_reminders() -> int:
    with SessionLocal() as db:
        return service.queue_reminders(db)


@celery_app.task(name="appointments.expire_stale_pending")
def expire_stale_pending() -> int:
    with SessionLocal() as db:
        return service.expire_stale_pending(db)
