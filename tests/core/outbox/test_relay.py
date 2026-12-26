from datetime import timedelta
from uuid import UUID, uuid4

import pytest
import sqlalchemy as sa
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import DataChangedError, ExternalServiceError
from lumen.core.outbox import OutboxMessage, OutboxRelay, OutboxStatus, SqlAlchemyOutbox
from lumen.core.outbox.message import MAX_ATTEMPTS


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
    async def test_reports_an_empty_outbox(self, relay):
        assert await relay.relay_next() is False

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
    async def test_retries_a_message_whose_handler_failed(self, relay, handler, enqueue, session):
        handler.error = ExternalServiceError("Google answered 503")
        aggregate_id = await enqueue()

        await relay.relay_next()

        row = await message_row(session, aggregate_id)
        assert row.status == OutboxStatus.PENDING
        assert row.attempts == 1
        assert row.last_error == "Google answered 503"

    async def test_discards_the_work_of_a_failed_handler(self, relay, handler, enqueue, session):
        handler.writes = True
        handler.error = ExternalServiceError("Google answered 503")
        await enqueue()

        await relay.relay_next()

        assert await side_effects(session) == 0

    async def test_retries_a_message_whose_handler_lost_to_another_change(
        self, relay, handler, enqueue, session
    ):
        """GIVEN a handler whose update is refused because the row has changed since it was read
        WHEN the relay runs the message
        THEN the other writes of the handler are undone and the message waits for another try"""
        handler.writes = True
        handler.error = DataChangedError()
        aggregate_id = await enqueue()

        await relay.relay_next()

        row = await message_row(session, aggregate_id)
        assert (row.status, row.attempts) == (OutboxStatus.PENDING, 1)
        assert row.last_error == "The data has changed, load it again"
        assert await side_effects(session) == 0

    async def test_logs_an_unexpected_error(self, relay, handler, enqueue, caplog):
        handler.error = KeyError("id")
        await enqueue()

        await relay.relay_next()

        assert "Handling outbox message" in caplog.text

    async def test_retries_a_message_without_a_handler(self, relay, session):
        aggregate_id = uuid4()
        await SqlAlchemyOutbox(session).enqueue(aggregate_id, Unhandled())
        await session.commit()

        await relay.relay_next()

        assert (await message_row(session, aggregate_id)).attempts == 1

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
    async def test_handles_every_due_message(self, relay, handler, enqueue, session):
        first = await enqueue("first")
        second = await enqueue("second")

        await relay()

        assert {message.aggregate_id for message in handler.handled} == {first, second}
        for aggregate_id in (first, second):
            assert (await message_row(session, aggregate_id)).status == OutboxStatus.DONE
