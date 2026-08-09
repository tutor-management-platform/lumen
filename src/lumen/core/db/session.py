from collections.abc import AsyncGenerator
from functools import lru_cache
from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from lumen.core.config import get_settings
from lumen.core.db.uow import UnitOfWork


@lru_cache
def get_engine() -> AsyncEngine:
    return create_async_engine(get_settings().database_url, pool_pre_ping=True)


@lru_cache
def get_session_factory() -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(get_engine(), expire_on_commit=False)


async def get_uow() -> AsyncGenerator[UnitOfWork]:
    async with UnitOfWork(get_session_factory()) as uow:
        yield uow


def get_session(uow: Annotated[UnitOfWork, Depends(get_uow)]) -> AsyncSession:
    return uow.session
