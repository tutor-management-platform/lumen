import asyncio
import signal
from collections.abc import Iterator
from contextlib import asynccontextmanager
from datetime import timedelta
from uuid import UUID, uuid4

import pytest
import sqlalchemy as sa
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from lumen.core.db.uow import UnitOfWork
from lumen.core.outbox import (
    OutboxMessage,
    OutboxRelay,
    OutboxStatus,
    SqlAlchemyOutbox,
    relaying,
)
from lumen.core.outbox.message import MAX_ATTEMPTS
from lumen.shared.errors import ExternalServiceError


class Pinged(BaseModel):
    note: str


class Unhandled(BaseModel):
    pass


class Handler:
    def __init__(self) -> None:
        self.error: Exception | None = None
        self.writes = False
        self.handled: list[OutboxMessage] = []

    async def __call__(self, uow: UnitOfWork, message: OutboxMessage) -> None:
        self.handled.append(message)
        if self.writes:
            await SqlAlchemyOutbox(uow.session).enqueue(uuid4(), Pinged(note="side effect"))
        if self.error is not None:
            raise self.error


@pytest.fixture
def handler() -> Handler:
    return Handler()


@pytest.fixture
def relay(session, handler) -> OutboxRelay:
    session_factory = async_sessionmaker(session.bind, expire_on_commit=False)
    return OutboxRelay(session_factory, {"Pinged": handler}, timedelta(minutes=5))


@pytest.fixture
def enqueue(session):
    async def store(note: str = "hi", aggregate_id: UUID | None = None) -> UUID:
        aggregate_id = aggregate_id or uuid4()
        await SqlAlchemyOutbox(session).enqueue(aggregate_id, Pinged(note=note))
        await session.commit()
        return aggregate_id

    return store


async def message_row(session: AsyncSession, aggregate_id: UUID) -> sa.Row:
    return (
        await session.execute(
            sa.text("SELECT status, attempts, last_error FROM outbox WHERE aggregate_id = :id"),
            {"id": aggregate_id},
        )
    ).one()


async def side_effects(session: AsyncSession) -> int:
    return (
        await session.execute(
            sa.text("SELECT count(*) FROM outbox WHERE payload->>'note' = 'side effect'")
        )
    ).scalar_one()


class TestRelayNext:
    # GIVEN an empty outbox
    # WHEN the relay handles the next message
    # THEN it reports that there was nothing to do
    async def test_reports_an_empty_outbox(self, relay):
        assert await relay.relay_next() is False

    # GIVEN a waiting message and a handler that writes to the database
    # WHEN the relay handles the next message
    # THEN the handler gets it, its writes are saved, and the message is done
    async def test_hands_the_message_to_its_handler(self, relay, handler, enqueue, session):
        handler.writes = True
        aggregate_id = await enqueue("hi")

        assert await relay.relay_next() is True

        [message] = handler.handled
        assert message.aggregate_id == aggregate_id
        assert message.payload == {"note": "hi"}
        assert (await message_row(session, aggregate_id)).status == OutboxStatus.DONE
        assert await side_effects(session) == 1


class TestFailure:
    # GIVEN a handler that fails
    # WHEN the relay handles the next message
    # THEN the message waits for a retry with the attempt and the error recorded
    async def test_retries_a_message_whose_handler_failed(self, relay, handler, enqueue, session):
        handler.error = ExternalServiceError("Google answered 503")
        aggregate_id = await enqueue()

        await relay.relay_next()

        row = await message_row(session, aggregate_id)
        assert row.status == OutboxStatus.PENDING
        assert row.attempts == 1
        assert row.last_error == "Google answered 503"

    # GIVEN a handler that writes to the database and then fails
    # WHEN the relay handles the next message
    # THEN what the handler wrote is rolled back
    async def test_discards_the_work_of_a_failed_handler(self, relay, handler, enqueue, session):
        handler.writes = True
        handler.error = ExternalServiceError("Google answered 503")
        await enqueue()

        await relay.relay_next()

        assert await side_effects(session) == 0

    # GIVEN a handler that fails with an unexpected error
    # WHEN the relay handles the next message
    # THEN the error is written to the log
    async def test_logs_an_unexpected_error(self, relay, handler, enqueue, caplog):
        handler.error = KeyError("id")
        await enqueue()

        await relay.relay_next()

        assert "Handling outbox message" in caplog.text

    # GIVEN a message of a type that has no handler
    # WHEN the relay handles the next message
    # THEN the attempt is counted as failed
    async def test_retries_a_message_without_a_handler(self, relay, session):
        aggregate_id = uuid4()
        await SqlAlchemyOutbox(session).enqueue(aggregate_id, Unhandled())
        await session.commit()

        await relay.relay_next()

        assert (await message_row(session, aggregate_id)).attempts == 1

    # GIVEN a message with one attempt left and a handler that fails
    # WHEN the relay handles the next message
    # THEN the message is dead, and this is written to the log
    async def test_gives_up_after_the_last_attempt(self, relay, handler, enqueue, session, caplog):
        handler.error = ExternalServiceError("Google answered 503")
        aggregate_id = await enqueue()
        await session.execute(
            sa.text("UPDATE outbox SET attempts = :attempts"), {"attempts": MAX_ATTEMPTS - 1}
        )
        await session.commit()

        await relay.relay_next()

        assert (await message_row(session, aggregate_id)).status == OutboxStatus.DEAD
        assert "Giving up on outbox message" in caplog.text


class TestDrain:
    # GIVEN two waiting messages
    # WHEN the relay is run
    # THEN it handles both, and both are done
    async def test_handles_every_due_message(self, relay, handler, enqueue, session):
        first = await enqueue("first")
        second = await enqueue("second")

        await relay()

        assert {message.aggregate_id for message in handler.handled} == {first, second}
        for aggregate_id in (first, second):
            assert (await message_row(session, aggregate_id)).status == OutboxStatus.DONE


class TestRelaying:
    @pytest.fixture
    async def listener(self, monkeypatch) -> asyncio.Future[None]:
        listener = asyncio.get_running_loop().create_future()

        @asynccontextmanager
        async def listening(*args):
            yield listener
            listener.cancel()

        monkeypatch.setattr("lumen.core.outbox.relay.listening", listening)
        monkeypatch.setattr("lumen.core.outbox.relay.get_session_factory", lambda: None)
        return listener

    @pytest.fixture
    def signals(self) -> Iterator[list[int]]:
        received: list[int] = []
        previous = signal.signal(signal.SIGTERM, lambda number, _: received.append(number))
        yield received
        signal.signal(signal.SIGTERM, previous)

    # GIVEN a running relay
    # WHEN its task is cancelled or fails
    # THEN this is logged, and the process is asked to stop so that it is started again
    @pytest.mark.parametrize(
        "stop",
        [
            lambda listener: listener.cancel(),
            lambda listener: listener.set_exception(RuntimeError("boom")),
        ],
        ids=["cancelled", "failed"],
    )
    async def test_stops_the_process_when_the_relay_stops(
        self, settings, listener, signals, caplog, stop
    ):
        async with relaying(settings, {}):
            stop(listener)
            await asyncio.sleep(0)

            assert signals == [signal.SIGTERM]
        assert "The outbox relay has stopped" in caplog.text

    # GIVEN a running relay
    # WHEN the application shuts down
    # THEN the caller had the task of the relay, and the process gets no signal
    async def test_stays_silent_on_a_normal_shutdown(self, settings, listener, signals):
        async with relaying(settings, {}) as task:
            assert task is listener
        await asyncio.sleep(0)

        assert listener.cancelled()
        assert signals == []
