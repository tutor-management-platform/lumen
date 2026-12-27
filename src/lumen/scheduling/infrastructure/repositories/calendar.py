from uuid import UUID

from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute

from lumen.scheduling.domain.ports import CalendarEventRepository, CalendarSyncRepository
from lumen.scheduling.infrastructure.models import CalendarSyncModel
from lumen.shared.domain.ids import UserId


class SqlAlchemyCalendarSyncRepository(CalendarSyncRepository):
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_calendar(self, tutor_id: UserId) -> str | None:
        return (
            await self.session.execute(
                select(CalendarSyncModel.calendar_id).where(CalendarSyncModel.tutor_id == tutor_id)
            )
        ).scalar_one_or_none()

    async def get_active_calendar(self, tutor_id: UserId) -> str | None:
        return (
            await self.session.execute(
                select(CalendarSyncModel.calendar_id).where(
                    CalendarSyncModel.tutor_id == tutor_id, CalendarSyncModel.active
                )
            )
        ).scalar_one_or_none()

    async def activate(self, tutor_id: UserId, calendar_id: str) -> None:
        await self.session.execute(
            insert(CalendarSyncModel)
            .values(tutor_id=tutor_id, calendar_id=calendar_id, active=True)
            .on_conflict_do_update(
                index_elements=["tutor_id"], set_={"calendar_id": calendar_id, "active": True}
            )
        )

    async def pause(self, tutor_id: UserId) -> None:
        await self.session.execute(
            update(CalendarSyncModel)
            .where(CalendarSyncModel.tutor_id == tutor_id)
            .values(active=False)
        )

    async def delete_calendar(self, tutor_id: UserId, calendar_id: str) -> None:
        await self.session.execute(
            delete(CalendarSyncModel).where(
                CalendarSyncModel.tutor_id == tutor_id,
                CalendarSyncModel.calendar_id == calendar_id,
            )
        )


class SqlAlchemyCalendarEventRepository(CalendarEventRepository):
    def __init__(self, session: AsyncSession, owner_id: InstrumentedAttribute[UUID]) -> None:
        self.session = session
        self.owner_id = owner_id
        self.model = owner_id.class_

    async def get_calendar(self, owner_id: UUID) -> str | None:
        return (
            await self.session.execute(
                select(self.model.calendar_id).where(self.owner_id == owner_id)
            )
        ).scalar_one_or_none()

    async def save(self, owner_id: UUID, calendar_id: str) -> None:
        await self.session.execute(
            insert(self.model)
            .values({self.owner_id: owner_id, "calendar_id": calendar_id})
            .on_conflict_do_update(
                index_elements=[self.owner_id], set_={"calendar_id": calendar_id}
            )
        )

    async def delete(self, owner_id: UUID) -> None:
        await self.session.execute(delete(self.model).where(self.owner_id == owner_id))
