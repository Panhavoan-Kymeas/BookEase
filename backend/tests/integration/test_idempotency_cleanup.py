from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import clock
from app.modules.idempotency import service
from app.modules.idempotency.models import IdempotencyRecord
from tests.factories import make_user


def test_delete_expired_keeps_live_records(db_session: Session):
    user = make_user(db_session)
    now = clock.now()
    for key, expires in (("old", now - timedelta(minutes=1)), ("live", now + timedelta(hours=1))):
        db_session.add(
            IdempotencyRecord(
                user_id=user.id, scope="s", key=key, request_hash="h", expires_at=expires
            )
        )
    db_session.commit()
    assert service.delete_expired(db_session) == 1
    assert db_session.scalars(select(IdempotencyRecord.key)).all() == ["live"]


def test_expired_key_can_be_reused(db_session: Session):
    user = make_user(db_session)
    db_session.add(
        IdempotencyRecord(
            user_id=user.id,
            scope="s",
            key="k",
            request_hash="old",
            response_status=201,
            response_body={},
            expires_at=clock.now() - timedelta(seconds=1),
        )
    )
    db_session.commit()
    claimed = service.claim(db_session, user.id, "s", "k", "new")
    assert isinstance(claimed, IdempotencyRecord) and claimed.request_hash == "new"
