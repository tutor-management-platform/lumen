import asyncio
from datetime import timedelta

import pytest
from redis.asyncio import Redis
from redis.asyncio.retry import Retry
from redis.backoff import NoBackoff

from lumen.core.errors import RateLimitExceededError
from lumen.core.ratelimit import RateLimit, RateLimiter

RULE = RateLimit(limit=3, window=timedelta(minutes=5))


@pytest.fixture
def limiter(redis_client) -> RateLimiter:
    return RateLimiter(redis_client)


async def exhaust(limiter: RateLimiter, key: str, rule: RateLimit = RULE) -> None:
    for _ in range(rule.limit):
        await limiter.hit(key, rule)


class TestHit:
    async def test_allows_requests_up_to_the_limit(self, limiter):
        await exhaust(limiter, "k")

    async def test_rejects_the_request_over_the_limit(self, limiter):
        await exhaust(limiter, "k")

        with pytest.raises(RateLimitExceededError) as error:
            await limiter.hit("k", RULE)

        assert 0 < error.value.retry_after <= 300

    async def test_recovers_after_the_window(self, limiter):
        rule = RateLimit(limit=1, window=timedelta(seconds=1))
        await limiter.hit("k", rule)
        with pytest.raises(RateLimitExceededError):
            await limiter.hit("k", rule)

        await asyncio.sleep(1.1)

        await limiter.hit("k", rule)

    async def test_keeps_keys_isolated(self, limiter):
        await exhaust(limiter, "attacker")

        await limiter.hit("bystander", RULE)

    async def test_does_not_extend_the_window_on_every_hit(self, limiter, redis_client):
        await limiter.hit("k", RULE)
        await redis_client.expire("ratelimit:k", 10)

        await limiter.hit("k", RULE)

        assert await redis_client.ttl("ratelimit:k") <= 10


class TestCheck:
    async def test_does_not_count_the_request(self, limiter):
        for _ in range(RULE.limit + 1):
            await limiter.check("k", RULE)

        await exhaust(limiter, "k")

    async def test_rejects_once_the_limit_is_reached(self, limiter):
        await exhaust(limiter, "k")

        with pytest.raises(RateLimitExceededError) as error:
            await limiter.check("k", RULE)

        assert 0 < error.value.retry_after <= 300


class TestReset:
    async def test_clears_the_counter(self, limiter):
        await exhaust(limiter, "k")

        await limiter.reset("k")

        await limiter.check("k", RULE)


class TestUnavailableStore:
    @pytest.fixture
    async def limiter(self):
        client = Redis(port=1, socket_connect_timeout=0.1, retry=Retry(NoBackoff(), retries=0))
        yield RateLimiter(client)
        await client.aclose()

    async def test_lets_requests_through(self, limiter):
        for _ in range(RULE.limit + 1):
            await limiter.hit("k", RULE)
            await limiter.check("k", RULE)
            await limiter.reset("k")
