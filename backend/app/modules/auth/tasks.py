from app.core.database import SessionLocal
from app.modules.auth.service import delete_expired_refresh_tokens
from app.worker.celery_app import celery_app


@celery_app.task(name="auth.cleanup_refresh_tokens")
def cleanup_refresh_tokens() -> int:
    with SessionLocal() as db:
        return delete_expired_refresh_tokens(db)
