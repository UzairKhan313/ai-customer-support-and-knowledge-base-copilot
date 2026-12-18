"""
M46: limit how fast anonymous visitors can send messages (the widget has no login).

Fixed one-minute windows in Redis: INCR a counter, give it a 60 s expiry on the first hit,
refuse once it passes the limit. Simple, shared by every API process, and old counters
clean themselves up. Protects the free LLM quota from a single visitor or a script.
"""

import logging
from typing import Protocol

from redis.exceptions import RedisError

from app.core.queue import get_redis

logger = logging.getLogger(__name__)

WINDOW_SECONDS = 60


class RateLimiter(Protocol):
    async def hit(self, key: str, limit: int) -> int | None:
        """Count one request; None if allowed, else the seconds to wait."""
        ...


class RedisRateLimiter:
    async def hit(self, key: str, limit: int) -> int | None:
        redis = get_redis()
        if redis is None:
            # Fail OPEN: an outage of the limiter shouldn't take every website's chat down
            logger.warning("Rate limiter skipped: Redis isn't connected")
            return None
        try:
            async with redis.pipeline(transaction=True) as pipe:
                pipe.incr(key)
                pipe.expire(key, WINDOW_SECONDS, nx=True)  # only the first hit sets it
                pipe.ttl(key)
                count, _, ttl = await pipe.execute()
        except RedisError:
            logger.warning("Rate limiter skipped: Redis error", exc_info=True)
            return None
        if count > limit:
            return max(int(ttl), 1)
        return None


def get_rate_limiter() -> RateLimiter:
    """A dependency, so tests can swap in an in-memory limiter."""
    return RedisRateLimiter()
