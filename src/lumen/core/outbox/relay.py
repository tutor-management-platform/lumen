import asyncio
import logging
import signal
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping
from contextlib import asynccontextmanager
from datetime import timedelta

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from lumen.core.config import Settings
from lumen.core.db.notifications import listening
from lumen.core.db.session import get_session_factory
from lumen.core.db.uow import UnitOfWork
from lumen.core.outbox.message import OutboxMessage, OutboxStatus
from lumen.core.outbox.repository import OUTBOX_CHANNEL, SqlAlchemyOutbox
from lumen.shared.errors import ExternalServiceError, StorageUnavailableError

log = logging.getLogger(__name__)

type OutboxHandler = Callable[[UnitOfWork, OutboxMessage], Awaitable[None]]


class OutboxRelay:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        handlers: Mapping[str, OutboxHandler],
        lease: timedelta,
    ) -> None:
        self.session_factory = session_factory
        self.handlers = handlers
        self.lease = lease

    async def __call__(self) -> None:
        while await self.relay_next():
            pass

    async def relay_next(self) -> bool:
        async with UnitOfWork(self.session_factory) as uow:
            message = await SqlAlchemyOutbox(uow.session).claim(self.lease)
        if message is None:
            return False

        try:
            async with UnitOfWork(self.session_factory) as uow:
                await self.handlers[message.type](uow, message)
        except (ExternalServiceError, StorageUnavailableError) as error:
            await self._fail(message, error)
        except Exception as error:
            log.exception("Handling outbox message %s (%s) failed", message.id, message.type)
            await self._fail(message, error)
        else:
            async with UnitOfWork(self.session_factory) as uow:
                await SqlAlchemyOutbox(uow.session).complete(message.id)
        return True

    async def _fail(self, message: OutboxMessage, error: Exception) -> None:
        message.fail(str(error))
        if message.status is OutboxStatus.DEAD:
            log.warning("Giving up on outbox message %s (%s): %s", message.id, message.type, error)
        async with UnitOfWork(self.session_factory) as uow:
            await SqlAlchemyOutbox(uow.session).fail(message)


def _stop_the_process(relay: asyncio.Task[None]) -> None:
    log.critical(
        "The outbox relay has stopped, stopping the application",
        exc_info=None if relay.cancelled() else relay.exception(),
    )
    signal.raise_signal(signal.SIGTERM)


@asynccontextmanager
async def relaying(
    settings: Settings, handlers: Mapping[str, OutboxHandler]
) -> AsyncIterator[asyncio.Task[None]]:
    relay = OutboxRelay(get_session_factory(), handlers, timedelta(minutes=5))
    async with listening(
        settings.database_url, OUTBOX_CHANNEL, relay, timedelta(seconds=30)
    ) as task:
        task.add_done_callback(_stop_the_process)
        try:
            yield task
        finally:
            task.remove_done_callback(_stop_the_process)
