"""Redis cache-aside helpers — docs/ENGINEERING_DECISIONS.md §Redis caching / §Cache invalidation.

Fail-open: any Redis error is logged and treated as a miss / no-op. Availability uses a per-business
version number inside every key; bumping it invalidates all cached availability in O(1).
Bumps are registered on the SQLAlchemy session and executed only **after commit**, so a concurrent
request can't re-cache data from before the change, and a rolled-back change bumps nothing.
"""

import json
import logging
import uuid
from typing import Any

from redis import RedisError
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.redis import get_redis

log = logging.getLogger(__name__)

KEY_PREFIX = "cache"  # tests patch this to isolate their keys
_PENDING = "availability_invalidations"


def _enabled() -> bool:
    return get_settings().cache_enabled


def get_json(key: str) -> Any | None:
    if not _enabled():
        return None
    try:
        raw = get_redis().get(f"{KEY_PREFIX}:{key}")
    except RedisError:
        log.warning("cache.redis_unavailable", extra={"operation": "get"})
        return None
    return json.loads(raw) if raw else None  # type: ignore[arg-type]


def set_json(key: str, value: Any, ttl_seconds: int) -> None:
    if not _enabled():
        return
    try:
        get_redis().set(f"{KEY_PREFIX}:{key}", json.dumps(value), ex=ttl_seconds)
    except RedisError:
        log.warning("cache.redis_unavailable", extra={"operation": "set"})


def availability_version(business_id: uuid.UUID) -> int:
    if not _enabled():
        return 0
    try:
        return int(get_redis().get(f"{KEY_PREFIX}:avail:{business_id}:ver") or 0)  # type: ignore[arg-type]
    except RedisError:
        log.warning("cache.redis_unavailable", extra={"operation": "version"})
        return 0


def invalidate_availability(db: Session, business_id: uuid.UUID) -> None:
    """Call before committing a change that affects availability of `business_id`."""
    db.info.setdefault(_PENDING, set()).add(business_id)


@event.listens_for(Session, "after_commit")
def _bump_after_commit(session: Session) -> None:
    pending: set[uuid.UUID] = session.info.pop(_PENDING, set())
    if not pending or not _enabled():
        return
    try:
        pipe = get_redis().pipeline(transaction=False)
        for business_id in pending:
            pipe.incr(f"{KEY_PREFIX}:avail:{business_id}:ver")
        pipe.execute()
    except RedisError:
        # Cached availability may stay stale until its 60 s TTL; booking re-validates anyway.
        log.warning("cache.redis_unavailable", extra={"operation": "invalidate"})


@event.listens_for(Session, "after_rollback")
def _discard_on_rollback(session: Session) -> None:
    session.info.pop(_PENDING, None)


PUBLIC_TTL_SECONDS = 600


def cached_public(business_id: uuid.UUID, name: str, ttl_seconds: int, compute):  # type: ignore[no-untyped-def]
    """Cache-aside for public per-business data, keyed by the business's version number, so every
    invalidation of the business (see `invalidate_availability`) also invalidates this."""
    key = f"pub:{business_id}:v{availability_version(business_id)}:{name}"
    cached = get_json(key)
    if cached is not None:
        return cached
    value = compute()
    set_json(key, value, ttl_seconds)
    return value
