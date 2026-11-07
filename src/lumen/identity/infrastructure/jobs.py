import logging
from datetime import timedelta

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from lumen.core.config import Settings
from lumen.core.db.uow import UnitOfWork
from lumen.identity.application.usecases.users import PurgeDeactivatedUsersUseCase
from lumen.identity.infrastructure.db.repositories import SqlAlchemyUserRepository
from lumen.shared.domain.mixins import utcnow

log = logging.getLogger(__name__)

PURGE_LOCK = func.hashtext("purge_deactivated_users")


async def purge_deactivated_users(
    session_factory: async_sessionmaker[AsyncSession], retention: timedelta
) -> int:
    async with UnitOfWork(session_factory) as uow:
        if not await uow.session.scalar(select(func.pg_try_advisory_xact_lock(PURGE_LOCK))):
            log.info("Another instance is purging deactivated users, skipping")
            return 0
        purge = PurgeDeactivatedUsersUseCase(uow, SqlAlchemyUserRepository(uow.session), retention)
        purged = await purge(utcnow())
    log.info("Purged %d deactivated users", purged)
    return purged


def build_scheduler(
    session_factory: async_sessionmaker[AsyncSession], settings: Settings
) -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler()
    scheduler.add_job(
        purge_deactivated_users,
        "interval",
        hours=1,
        args=[session_factory, settings.deactivated_user_retention],
    )
    return scheduler
