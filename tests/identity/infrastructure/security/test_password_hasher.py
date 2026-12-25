import asyncio
import statistics
import time

import pytest

from lumen.identity.infrastructure import security as password_hasher
from lumen.identity.infrastructure.security import Argon2PasswordHasher

pytestmark = pytest.mark.asyncio(loop_scope="function")


@pytest.fixture(autouse=True)
def production_cost(monkeypatch):
    monkeypatch.setattr(password_hasher, "MEMORY_COST", 19456)
    monkeypatch.setattr(password_hasher, "TIME_COST", 2)
    password_hasher._dummy_hash.cache_clear()
    yield
    password_hasher._dummy_hash.cache_clear()


@pytest.fixture
def hasher() -> Argon2PasswordHasher:
    return Argon2PasswordHasher()


async def median_seconds(work, runs: int = 5) -> float:
    durations = []
    for _ in range(runs):
        start = time.perf_counter()
        await work()
        durations.append(time.perf_counter() - start)
    return statistics.median(durations)


class TestPasswordHasher:
    async def test_accepts_only_the_original_password(self, hasher):
        stored = await hasher.hash("s3cret!")

        assert await hasher.verify("s3cret!", stored)
        assert not await hasher.verify("wrong", stored)

    async def test_stores_a_salted_argon2id_hash_with_the_owasp_parameters(self, hasher):
        stored = await hasher.hash("s3cret!")

        assert stored.startswith("$argon2id$v=19$m=19456,t=2,p=1$")
        assert "s3cret!" not in stored
        assert len(stored) <= 255
        assert stored != await hasher.hash("s3cret!")

    async def test_reads_the_whole_password_past_the_old_bcrypt_limit(self, hasher):
        long_password = "a" * 100
        stored = await hasher.hash(long_password)

        assert not await hasher.verify("a" * 72, stored)
        assert await hasher.verify(long_password, stored)

    async def test_rejects_a_hash_it_did_not_produce(self, hasher):
        assert not await hasher.verify("s3cret!", "not-an-argon2-hash")

    async def test_a_doomed_check_costs_the_same_as_a_real_one(self, hasher):
        stored = await hasher.hash("s3cret!")
        await hasher.spend_verify_time("s3cret!")

        real = await median_seconds(lambda: hasher.verify("s3cret!", stored))
        doomed = await median_seconds(lambda: hasher.spend_verify_time("s3cret!"))

        assert 0.5 < doomed / real < 1.5


class TestKeepsTheEventLoopFree:
    async def ticks_during(self, work) -> int:
        ticks = 0

        async def tick() -> None:
            nonlocal ticks
            while True:
                await asyncio.sleep(0)
                ticks += 1

        ticker = asyncio.create_task(tick())
        await asyncio.sleep(0)
        await work()
        ticker.cancel()
        return ticks

    async def test_hashes_and_verifies_off_the_event_loop(self, hasher):
        stored = await hasher.hash("s3cret!")

        assert await self.ticks_during(lambda: hasher.hash("s3cret!")) > 100
        assert await self.ticks_during(lambda: hasher.verify("s3cret!", stored)) > 100

    async def test_a_blocking_hash_would_starve_the_loop(self, hasher):
        async def blocking() -> None:
            hasher.hasher.hash("s3cret!")

        assert await self.ticks_during(blocking) == 0
