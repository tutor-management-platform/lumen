import asyncio
from functools import cache
from secrets import token_urlsafe

from argon2 import PasswordHasher as Argon2Hasher
from argon2.exceptions import Argon2Error

from lumen.identity.domain.interfaces.security import PasswordHasher

MEMORY_COST = 19456
TIME_COST = 2
PARALLELISM = 1


def _build() -> Argon2Hasher:
    return Argon2Hasher(memory_cost=MEMORY_COST, time_cost=TIME_COST, parallelism=PARALLELISM)


@cache
def _dummy_hash() -> str:
    return _build().hash(token_urlsafe())


class Argon2PasswordHasher(PasswordHasher):
    def __init__(self) -> None:
        self.hasher = _build()

    async def hash(self, raw_password: str) -> str:
        return await asyncio.to_thread(self.hasher.hash, raw_password)

    async def verify(self, raw_password: str, password_hash: str) -> bool:
        return await asyncio.to_thread(self._verify, raw_password, password_hash)

    async def spend_verify_time(self, raw_password: str) -> None:
        await self.verify(raw_password, _dummy_hash())

    def _verify(self, raw_password: str, password_hash: str) -> bool:
        try:
            return self.hasher.verify(password_hash, raw_password)
        except (Argon2Error, ValueError):
            return False
