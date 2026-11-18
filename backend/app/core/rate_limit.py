"""Fixed-window rate limiting in Redis — docs/ENGINEERING_DECISIONS.md §Rate limiting.

Key: `rl:{name}:{subject}:{window_start}`; INCR + EXPIRE in one MULTI. On Redis failure the limiter
fails open (availability over protection) and logs a warning.
"""

import ipaddress
import logging
import time

from fastapi import Request
from redis import RedisError

from app.core.config import get_settings
from app.core.errors import RateLimitedError
from app.core.redis import get_redis

log = logging.getLogger(__name__)

KEY_PREFIX = "rl"  # tests patch this to isolate their counters


def client_ip(request: Request) -> str:
    """The peer address, or the last X-Forwarded-For hop if the peer is a trusted proxy."""
    peer = request.client.host if request.client else "unknown"
    if peer in get_settings().trusted_proxies:
        forwarded = request.headers.get("x-forwarded-for", "")
        hops = [h.strip() for h in forwarded.split(",") if h.strip()]
        if hops:
            try:
                return str(ipaddress.ip_address(hops[-1]))
            except ValueError:
                pass
    return peer


def hit(name: str, subject: str, limit: int, window_seconds: int) -> None:
    """Count one request; raise 429 when `limit` is exceeded within the current window."""
    if not get_settings().rate_limit_enabled:
        return
    now = int(time.time())
    window_start = now - now % window_seconds
    key = f"{KEY_PREFIX}:{name}:{subject}:{window_start}"
    try:
        pipe = get_redis().pipeline(transaction=True)
        pipe.incr(key)
        pipe.expire(key, window_seconds)
        count = int(pipe.execute()[0])
    except RedisError:
        log.warning("rate_limit.redis_unavailable", extra={"limit_name": name})
        return
    if count > limit:
        log.info("rate_limit.exceeded", extra={"limit_name": name})
        raise RateLimitedError(retry_after_seconds=window_start + window_seconds - now)


def limit_by_ip(name: str, limit: int, window_seconds: int):  # type: ignore[no-untyped-def]
    """Route dependency factory."""

    def dependency(request: Request) -> None:
        hit(name, client_ip(request), limit, window_seconds)

    return dependency
