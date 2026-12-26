from collections.abc import AsyncGenerator
from functools import lru_cache
from typing import Annotated

import asyncpg
from fastapi import Depends
from sqlalchemy import Engine, event
from sqlalchemy.engine import ExceptionContext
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
    return create_async_engine(
        get_settings().database_url, pool_pre_ping=True, hide_parameters=True
    )


@event.listens_for(Engine, "handle_error")
def _hide_values(context: ExceptionContext) -> None:
    error = context.original_exception
    cause = error.__cause__
    if context.sqlalchemy_exception is None or not isinstance(cause, asyncpg.PostgresError):
        return

    cause.detail = None
    if isinstance(cause, asyncpg.DataError):
        cause.args = ("invalid value",)
    error.args = (f"{type(cause).__name__}: {cause}",)
    context.sqlalchemy_exception.args = error.args


@lru_cache
def get_session_factory() -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(get_engine(), expire_on_commit=False)


async def get_uow() -> AsyncGenerator[UnitOfWork]:
    async with UnitOfWork(get_session_factory()) as uow:
        yield uow


def get_session(uow: Annotated[UnitOfWork, Depends(get_uow)]) -> AsyncSession:
    return uow.session
