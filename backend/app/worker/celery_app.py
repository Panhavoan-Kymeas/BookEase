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
    include=[  # task modules are registered here
        "app.modules.idempotency.tasks",
        "app.modules.notifications.tasks",
        "app.modules.appointments.tasks",
        "app.modules.auth.tasks",
    ],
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
    "dispatch-pending-notifications": {
        "task": "notifications.dispatch_pending",
        "schedule": 60.0,
    },
    "queue-appointment-reminders": {
        "task": "appointments.queue_reminders",
        "schedule": 300.0,
    },
    "expire-stale-pending-appointments": {
        "task": "appointments.expire_stale_pending",
        "schedule": 300.0,
    },
    "cleanup-refresh-tokens": {
        "task": "auth.cleanup_refresh_tokens",
        "schedule": 86400.0,
    },
    "cleanup-idempotency-records": {
        "task": "idempotency.cleanup_expired",
        "schedule": 3600.0,
    },
}


@celery_setup_logging.connect
def _configure_logging(**_: object) -> None:
    setup_logging(settings.log_level)
