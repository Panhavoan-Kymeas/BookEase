"""Idempotency keys — docs/ENGINEERING_DECISIONS.md §Idempotency.

`claim()` inserts the record inside the caller's transaction. A concurrent request with the same
key blocks on the unique index until the first transaction ends: if it committed, the second sees
the record and replays the stored response; if it rolled back, the second proceeds normally.
"""

import hashlib
import uuid
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import clock
from app.core.errors import BusinessRuleError
from app.modules.idempotency.models import IdempotencyRecord

TTL = timedelta(hours=24)


@dataclass(frozen=True)
class Replay:
    status_code: int
    body: dict[str, Any]


def request_hash(canonical_body: str) -> str:
    return hashlib.sha256(canonical_body.encode()).hexdigest()


def _find(db: Session, user_id: uuid.UUID, scope: str, key: str) -> IdempotencyRecord | None:
    return db.scalar(
        select(IdempotencyRecord).where(
            IdempotencyRecord.user_id == user_id,
            IdempotencyRecord.scope == scope,
            IdempotencyRecord.key == key,
        )
    )


def _replay(record: IdempotencyRecord, hash_: str) -> Replay:
    if record.request_hash != hash_:
        raise BusinessRuleError(
            "This Idempotency-Key was already used for a different request.",
            code="IDEMPOTENCY_KEY_REUSED",
        )
    return Replay(record.response_status or 200, record.response_body or {})


def claim(
    db: Session, user_id: uuid.UUID, scope: str, key: str, hash_: str
) -> IdempotencyRecord | Replay:
    existing = _find(db, user_id, scope, key)
    if existing is not None:
        if existing.expires_at > clock.now():
            return _replay(existing, hash_)
        db.execute(delete(IdempotencyRecord).where(IdempotencyRecord.id == existing.id))
    record = IdempotencyRecord(
        user_id=user_id,
        scope=scope,
        key=key,
        request_hash=hash_,
        expires_at=clock.now() + TTL,
    )
    try:
        with db.begin_nested():
            db.add(record)
    except IntegrityError:
        # A concurrent request with the same key committed first (we waited for it).
        winner = _find(db, user_id, scope, key)
        if winner is None:
            raise
        return _replay(winner, hash_)
    return record


def complete(
    record: IdempotencyRecord, status_code: int, body: dict[str, Any], resource_id: uuid.UUID
) -> None:
    """Store the response; the caller commits it together with the guarded change."""
    record.response_status = status_code
    record.response_body = body
    record.resource_id = resource_id


def delete_expired(db: Session) -> int:
    result = db.execute(
        delete(IdempotencyRecord).where(IdempotencyRecord.expires_at <= clock.now())
    )
    db.commit()
    return result.rowcount  # type: ignore[attr-defined, no-any-return]
