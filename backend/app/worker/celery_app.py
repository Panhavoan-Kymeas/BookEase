"""Celery application (worker + beat).

Reliability settings follow docs/ENGINEERING_DECISIONS.md (Background jobs): tasks are acknowledged
only after they finish, re-queued if a worker dies, and must be idempotent because they can run
more than once. Tasks receive ids, never ORM objects.
"""

from celery import Celery
from celery.signals import setup_logging as celery_setup_logging

from app.core.config import get_settings
from app.core.logging import setup_logging

settings = get_settings()

celery_app = Celery(
    "bookease",
    broker=settings.celery_broker_url,
    include=["app.modules.idempotency.tasks"],  # task modules are registered here
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_ignore_result=True,
    broker_connection_retry_on_startup=True,
)

celery_app.conf.beat_schedule = {
    "cleanup-idempotency-records": {
        "task": "idempotency.cleanup_expired",
        "schedule": 3600.0,
    },
}


@celery_setup_logging.connect
def _configure_logging(**_: object) -> None:
    setup_logging(settings.log_level)
