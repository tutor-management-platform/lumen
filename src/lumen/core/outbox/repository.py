from datetime import timedelta
from typing import Any
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import func, or_, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.core.outbox.message import OutboxMessage, OutboxStatus
from lumen.core.outbox.model import IS_OPEN, OutboxModel
from lumen.core.outbox.outbox import Outbox

OUTBOX_CHANNEL = "outbox"
OPEN = (OutboxStatus.PENDING, OutboxStatus.PROCESSING)


class SqlAlchemyOutbox(Outbox):
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def enqueue(self, aggregate_id: UUID, event: BaseModel) -> None:
        statement = insert(OutboxModel).values(
            type=type(event).__name__,
            aggregate_id=aggregate_id,
            payload=event.model_dump(mode="json"),
        )
        await self.session.execute(
            statement.on_conflict_do_update(
                index_elements=["type", "aggregate_id"],
                index_where=text(IS_OPEN),
                set_={
                    "payload": statement.excluded.payload,
                    "status": OutboxStatus.PENDING,
                    "attempts": 0,
                    "next_attempt_at": func.now(),
                    "last_error": None,
                },
            )
        )
        await self.session.execute(select(func.pg_notify(OUTBOX_CHANNEL, "")))

    async def claim(self, lease: timedelta) -> OutboxMessage | None:
        due = (
            select(OutboxModel.id)
            .where(
                OutboxModel.status.in_(OPEN),
                OutboxModel.next_attempt_at <= func.now(),
                or_(OutboxModel.locked_until.is_(None), OutboxModel.locked_until < func.now()),
            )
            .order_by(OutboxModel.next_attempt_at, OutboxModel.id)
            .limit(1)
            .with_for_update(skip_locked=True)
            .scalar_subquery()
        )
        model = (
            await self.session.execute(
                update(OutboxModel)
                .where(OutboxModel.id == due)
                .values(status=OutboxStatus.PROCESSING, locked_until=func.now() + lease)
                .returning(OutboxModel)
                .execution_options(synchronize_session=False)
            )
        ).scalar_one_or_none()
        return OutboxMessage.model_validate(model) if model else None

    async def complete(self, message_id: int) -> None:
        await self._release(message_id, {"status": OutboxStatus.DONE})

    async def fail(self, message: OutboxMessage) -> None:
        await self._release(
            message.id,
            {
                "status": message.status,
                "attempts": message.attempts,
                "next_attempt_at": message.next_attempt_at,
                "last_error": message.last_error,
            },
        )

    async def _release(self, message_id: int, outcome: dict[str, Any]) -> None:
        await self.session.execute(
            update(OutboxModel)
            .where(OutboxModel.id == message_id, OutboxModel.status == OutboxStatus.PROCESSING)
            .values(**outcome)
        )
        await self.session.execute(
            update(OutboxModel).where(OutboxModel.id == message_id).values(locked_until=None)
        )
