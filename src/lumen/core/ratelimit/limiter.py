import logging
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import timedelta

from redis.asyncio import Redis
from redis.exceptions import RedisError

from lumen.core.errors import RateLimitExceededError

log = logging.getLogger(__name__)

KEY_PREFIX = "ratelimit:"


@dataclass(frozen=True, slots=True)
class RateLimit:
    limit: int
    window: timedelta


@contextmanager
def _fail_open() -> Iterator[None]:
    try:
        yield
    except RedisError as error:
        log.warning("Rate limit store unavailable, letting the request through: %s", error)


class RateLimiter:
    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    async def hit(self, key: str, rule: RateLimit) -> None:
        with _fail_open():
            async with self._redis.pipeline(transaction=True) as pipe:
                pipe.incr(KEY_PREFIX + key)
                pipe.expire(KEY_PREFIX + key, rule.window, nx=True)
                pipe.ttl(KEY_PREFIX + key)
                count, _, ttl = await pipe.execute()
            if count > rule.limit:
                raise RateLimitExceededError(max(ttl, 1))

    async def check(self, key: str, rule: RateLimit) -> None:
        with _fail_open():
            async with self._redis.pipeline(transaction=True) as pipe:
                pipe.get(KEY_PREFIX + key)
                pipe.ttl(KEY_PREFIX + key)
                count, ttl = await pipe.execute()
            if count is not None and int(count) >= rule.limit:
                raise RateLimitExceededError(max(ttl, 1))

    async def reset(self, key: str) -> None:
        with _fail_open():
            await self._redis.delete(KEY_PREFIX + key)
