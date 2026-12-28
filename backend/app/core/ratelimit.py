"""Fixed-window counters in Redis.

If Redis is unreachable requests are allowed and the failure is logged: an outage of the limiter
should not lock every researcher out.
"""

import logging
from functools import lru_cache

import redis

from app.core.config import get_settings
from app.core.errors import AppError

log = logging.getLogger(__name__)


@lru_cache
def get_redis() -> redis.Redis:
    return redis.Redis.from_url(get_settings().redis_url, socket_timeout=2, socket_connect_timeout=2)


def _too_many(ttl: int) -> AppError:
    ttl = max(ttl, 1)
    return AppError(
        429,
        "rate_limited",
        f"Too many attempts. Try again in {ttl} seconds.",
        headers={"Retry-After": str(ttl)},
    )


def hit(bucket: str, limit: int, window: int) -> None:
    """Count one event and raise 429 once more than `limit` happened in the window."""
    if not get_settings().rate_limit_enabled:
        return
    key = f"rl:{bucket}"
    try:
        pipe = get_redis().pipeline()
        pipe.set(key, 0, ex=window, nx=True)
        pipe.incr(key)
        pipe.ttl(key)
        _, count, ttl = pipe.execute()
    except redis.RedisError:
        log.exception("rate limiter unavailable")
        return
    if count > limit:
        raise _too_many(ttl)


def check(bucket: str, limit: int) -> None:
    """Raise 429 if the bucket is already full, without counting this call."""
    if not get_settings().rate_limit_enabled:
        return
    try:
        pipe = get_redis().pipeline()
        pipe.get(f"rl:{bucket}")
        pipe.ttl(f"rl:{bucket}")
        count, ttl = pipe.execute()
    except redis.RedisError:
        log.exception("rate limiter unavailable")
        return
    if count is not None and int(count) >= limit:
        raise _too_many(ttl)
