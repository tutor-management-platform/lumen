from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.scheduling.domain.interfaces.repositories import CalendarSyncRepository
from lumen.scheduling.infrastructure.db.models import CalendarEventModel, CalendarSyncModel
from lumen.shared.domain.ids import LessonId, UserId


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

    async def get_event_calendar(self, lesson_id: LessonId) -> str | None:
        return (
            await self.session.execute(
                select(CalendarEventModel.calendar_id).where(
                    CalendarEventModel.lesson_id == lesson_id
                )
            )
        ).scalar_one_or_none()

    async def save_event(self, lesson_id: LessonId, calendar_id: str) -> None:
        await self.session.execute(
            insert(CalendarEventModel)
            .values(lesson_id=lesson_id, calendar_id=calendar_id)
            .on_conflict_do_update(index_elements=["lesson_id"], set_={"calendar_id": calendar_id})
        )

    async def delete_event(self, lesson_id: LessonId) -> None:
        await self.session.execute(
            delete(CalendarEventModel).where(CalendarEventModel.lesson_id == lesson_id)
        )
