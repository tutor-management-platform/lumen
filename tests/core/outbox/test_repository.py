import asyncio
from collections.abc import AsyncIterator
from datetime import timedelta
from uuid import UUID, uuid4

import asyncpg
import pytest
import sqlalchemy as sa
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.core.outbox import OUTBOX_CHANNEL, OutboxStatus, SqlAlchemyOutbox
from lumen.core.outbox.message import MAX_ATTEMPTS
from lumen.shared.domain.mixins import utcnow

LEASE = timedelta(minutes=5)


class Pinged(BaseModel):
    note: str


@pytest.fixture
def outbox(session) -> SqlAlchemyOutbox:
    return SqlAlchemyOutbox(session)


@pytest.fixture
def aggregate_id() -> UUID:
    return uuid4()


async def rows(session: AsyncSession) -> list[sa.Row]:
    return list(
        await session.execute(
            sa.text(
                "SELECT type, aggregate_id, payload, status, attempts, next_attempt_at, "
                "locked_until, last_error FROM outbox ORDER BY id"
            )
        )
    )


async def only_row(session: AsyncSession) -> sa.Row:
    [row] = await rows(session)
    return row


@pytest.fixture
async def notifications(database_env) -> AsyncIterator[asyncio.Queue[str]]:
    received: asyncio.Queue[str] = asyncio.Queue()
    connection = await asyncpg.connect(
        host=database_env["POSTGRES_HOST"],
        port=int(database_env["POSTGRES_PORT"]),
        user=database_env["POSTGRES_USER"],
        password=database_env["POSTGRES_PASSWORD"],
        database=database_env["POSTGRES_DB"],
    )
    await connection.add_listener(OUTBOX_CHANNEL, lambda *args: received.put_nowait(args[3]))
    try:
        yield received
    finally:
        await connection.close()


class TestEnqueue:
    async def test_stores_the_event_under_its_type(self, outbox, session, aggregate_id):
        await outbox.enqueue(aggregate_id, Pinged(note="hi"))

        row = await only_row(session)
        assert row.type == "Pinged"
        assert row.aggregate_id == aggregate_id
        assert row.payload == {"note": "hi"}
        assert row.status == OutboxStatus.PENDING
        assert row.attempts == 0

    async def test_keeps_one_open_message_per_aggregate(self, outbox, session, aggregate_id):
        await outbox.enqueue(aggregate_id, Pinged(note="first"))

        await outbox.enqueue(aggregate_id, Pinged(note="second"))

        assert (await only_row(session)).payload == {"note": "second"}

    async def test_keeps_merging_once_postgres_reuses_a_generic_plan(
        self, outbox, session, aggregate_id
    ):
        for attempt in range(10):
            await outbox.enqueue(aggregate_id, Pinged(note=str(attempt)))

        assert (await only_row(session)).payload == {"note": "9"}

    async def test_keeps_aggregates_apart(self, outbox, session, aggregate_id):
        await outbox.enqueue(aggregate_id, Pinged(note="mine"))
        await outbox.enqueue(uuid4(), Pinged(note="theirs"))

        assert len(await rows(session)) == 2

    async def test_resets_a_failed_message(self, outbox, session, aggregate_id):
        await outbox.enqueue(aggregate_id, Pinged(note="hi"))
        message = await outbox.claim(LEASE)
        message.fail("Google answered 503")
        await outbox.fail(message)

        await outbox.enqueue(aggregate_id, Pinged(note="hi"))

        row = await only_row(session)
        assert row.attempts == 0
        assert row.last_error is None
        assert await outbox.claim(LEASE) is not None

    async def test_opens_a_new_message_once_the_last_one_is_done(
        self, outbox, session, aggregate_id
    ):
        await outbox.enqueue(aggregate_id, Pinged(note="first"))
        await outbox.complete((await outbox.claim(LEASE)).id)

        await outbox.enqueue(aggregate_id, Pinged(note="second"))

        assert [row.status for row in await rows(session)] == [
            OutboxStatus.DONE,
            OutboxStatus.PENDING,
        ]

    async def test_notifies_listeners_once_committed(
        self, outbox, session, notifications, aggregate_id
    ):
        await outbox.enqueue(aggregate_id, Pinged(note="hi"))
        assert notifications.empty()

        await session.commit()

        assert await asyncio.wait_for(notifications.get(), timeout=5) == ""

    async def test_stays_silent_when_rolled_back(
        self, outbox, session, notifications, aggregate_id
    ):
        await outbox.enqueue(aggregate_id, Pinged(note="hi"))

        await session.rollback()
        await asyncio.sleep(0.2)

        assert notifications.empty()


class TestClaim:
    async def test_returns_nothing_from_an_empty_outbox(self, outbox):
        assert await outbox.claim(LEASE) is None

    async def test_leases_a_due_message(self, outbox, session, aggregate_id):
        await outbox.enqueue(aggregate_id, Pinged(note="hi"))

        message = await outbox.claim(LEASE)

        assert message.type == "Pinged"
        assert message.aggregate_id == aggregate_id
        assert message.payload == {"note": "hi"}
        row = await only_row(session)
        assert row.status == OutboxStatus.PROCESSING
        assert row.locked_until is not None

    async def test_skips_a_leased_message(self, outbox, aggregate_id):
        await outbox.enqueue(aggregate_id, Pinged(note="hi"))
        await outbox.claim(LEASE)

        assert await outbox.claim(LEASE) is None

    async def test_takes_back_a_message_whose_lease_ran_out(self, outbox, aggregate_id):
        await outbox.enqueue(aggregate_id, Pinged(note="hi"))
        await outbox.claim(timedelta(seconds=-1))

        assert await outbox.claim(LEASE) is not None

    async def test_waits_for_a_retry_to_come_due(self, outbox, aggregate_id):
        await outbox.enqueue(aggregate_id, Pinged(note="hi"))
        message = await outbox.claim(LEASE)
        message.fail("Google answered 503")
        await outbox.fail(message)

        assert await outbox.claim(LEASE) is None

    async def test_skips_a_message_claimed_in_another_transaction(
        self, outbox, session, aggregate_id
    ):
        await outbox.enqueue(aggregate_id, Pinged(note="hi"))
        await session.commit()
        assert await outbox.claim(timedelta(seconds=-1)) is not None

        async with AsyncSession(session.bind) as other_session:
            assert await SqlAlchemyOutbox(other_session).claim(LEASE) is None


class TestComplete:
    async def test_marks_the_message_done(self, outbox, session, aggregate_id):
        await outbox.enqueue(aggregate_id, Pinged(note="hi"))

        await outbox.complete((await outbox.claim(LEASE)).id)

        row = await only_row(session)
        assert row.status == OutboxStatus.DONE
        assert row.locked_until is None

    async def test_keeps_a_message_enqueued_again_while_it_was_handled(
        self, outbox, session, aggregate_id
    ):
        await outbox.enqueue(aggregate_id, Pinged(note="first"))
        message = await outbox.claim(LEASE)
        await outbox.enqueue(aggregate_id, Pinged(note="second"))

        await outbox.complete(message.id)

        row = await only_row(session)
        assert row.status == OutboxStatus.PENDING
        assert row.payload == {"note": "second"}
        assert (await outbox.claim(LEASE)).payload == {"note": "second"}

    async def test_keeps_a_message_enqueued_again_leased_until_handled(self, outbox, aggregate_id):
        await outbox.enqueue(aggregate_id, Pinged(note="first"))
        await outbox.claim(LEASE)

        await outbox.enqueue(aggregate_id, Pinged(note="second"))

        assert await outbox.claim(LEASE) is None


class TestFail:
    async def test_schedules_a_retry(self, outbox, session, aggregate_id):
        await outbox.enqueue(aggregate_id, Pinged(note="hi"))
        message = await outbox.claim(LEASE)
        message.fail("Google answered 503")

        await outbox.fail(message)

        row = await only_row(session)
        assert row.status == OutboxStatus.PENDING
        assert row.attempts == 1
        assert row.last_error == "Google answered 503"
        assert row.next_attempt_at > utcnow()
        assert row.locked_until is None

    async def test_buries_a_message_out_of_attempts(self, outbox, session, aggregate_id):
        await outbox.enqueue(aggregate_id, Pinged(note="hi"))
        message = await outbox.claim(LEASE)
        message.attempts = MAX_ATTEMPTS - 1
        message.fail("Google answered 503")

        await outbox.fail(message)

        assert (await only_row(session)).status == OutboxStatus.DEAD

    async def test_leaves_a_message_enqueued_again_while_it_was_handled(
        self, outbox, session, aggregate_id
    ):
        await outbox.enqueue(aggregate_id, Pinged(note="first"))
        message = await outbox.claim(LEASE)
        await outbox.enqueue(aggregate_id, Pinged(note="second"))
        message.fail("Google answered 503")

        await outbox.fail(message)

        row = await only_row(session)
        assert row.status == OutboxStatus.PENDING
        assert row.attempts == 0
        assert row.last_error is None
        assert row.locked_until is None
