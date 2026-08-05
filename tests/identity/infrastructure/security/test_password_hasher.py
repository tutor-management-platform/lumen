import asyncio
import time

from lumen.identity.infrastructure.security import Argon2PasswordHasher


class TestPasswordHasher:
    hasher = Argon2PasswordHasher()

    async def test_accepts_the_original_password(self):
        assert await self.hasher.verify("s3cret!", await self.hasher.hash("s3cret!"))

    async def test_rejects_a_wrong_password(self):
        assert not await self.hasher.verify("wrong", await self.hasher.hash("s3cret!"))

    async def test_never_stores_the_password_itself(self):
        assert "s3cret!" not in await self.hasher.hash("s3cret!")

    async def test_salts_every_hash(self):
        assert await self.hasher.hash("s3cret!") != await self.hasher.hash("s3cret!")

    async def test_produces_an_argon2id_hash(self):
        assert (await self.hasher.hash("s3cret!")).startswith("$argon2id$")

    async def test_records_the_owasp_parameters_in_the_hash(self):
        assert "m=19456,t=2,p=1" in await self.hasher.hash("s3cret!")

    async def test_reads_the_whole_password_past_the_old_bcrypt_limit(self):
        long_password = "a" * 100

        assert not await self.hasher.verify("a" * 72, await self.hasher.hash(long_password))
        assert await self.hasher.verify(long_password, await self.hasher.hash(long_password))

    async def test_fits_the_password_hash_column(self):
        assert len(await self.hasher.hash("s3cret!")) <= 255

    async def test_rejects_a_hash_it_did_not_produce(self):
        assert not await self.hasher.verify("s3cret!", "not-an-argon2-hash")

    async def test_spends_a_verification_that_cannot_succeed(self):
        assert await self.hasher.spend_verify_time("s3cret!") is None

    async def test_costs_the_same_as_a_real_check(self):
        stored = await self.hasher.hash("s3cret!")

        start = time.perf_counter()
        await self.hasher.verify("s3cret!", stored)
        real = time.perf_counter() - start

        start = time.perf_counter()
        await self.hasher.spend_verify_time("s3cret!")
        doomed = time.perf_counter() - start

        assert 0.5 < doomed / real < 1.5


class TestKeepsTheEventLoopFree:
    hasher = Argon2PasswordHasher()
    concurrency = 8

    async def test_hashes_off_the_event_loop(self):
        start = time.perf_counter()
        for _ in range(self.concurrency):
            await self.hasher.hash("s3cret!")
        one_at_a_time = time.perf_counter() - start

        start = time.perf_counter()
        await asyncio.gather(*[self.hasher.hash("s3cret!") for _ in range(self.concurrency)])
        together = time.perf_counter() - start

        assert together < one_at_a_time / 2
