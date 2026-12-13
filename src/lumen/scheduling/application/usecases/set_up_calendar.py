from lumen.core.db.uow import UnitOfWork
from lumen.core.outbox import Outbox
from lumen.core.usecase import UseCase
from lumen.identity.domain.entities import User
from lumen.scheduling.application.calendar import CalendarProvider, SyncLessonCalendar
from lumen.scheduling.domain.interfaces.repositories import (
    CalendarSyncRepository,
    LessonRepository,
)
from lumen.shared.domain.ids import UserId

CALENDAR_NAME = "Lumen"


class SetUpCalendarUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        calendar_sync_repo: CalendarSyncRepository,
        lesson_repo: LessonRepository,
        outbox: Outbox,
        get_access_token: UseCase[[UserId], str | None],
        get_user: UseCase[[UserId], User],
        calendar_provider: CalendarProvider,
    ) -> None:
        self.uow = uow
        self.calendar_sync_repo = calendar_sync_repo
        self.lesson_repo = lesson_repo
        self.outbox = outbox
        self.get_access_token = get_access_token
        self.get_user = get_user
        self.calendar_provider = calendar_provider

    async def __call__(self, tutor_id: UserId) -> None:
        await self._set_up(tutor_id)
        await self.uow.commit()

    async def _set_up(self, tutor_id: UserId) -> None:
        access_token = await self.get_access_token(tutor_id)
        if access_token is None:
            await self.calendar_sync_repo.pause(tutor_id)
            return

        if await self.calendar_sync_repo.get_active_calendar(tutor_id) is not None:
            return

        calendar_id = await self.calendar_sync_repo.get_calendar(tutor_id)
        if calendar_id is None:
            user = await self.get_user(tutor_id)
            calendar_id = await self.calendar_provider.create_calendar(
                access_token, CALENDAR_NAME, user.timezone.key
            )

        await self.calendar_sync_repo.activate(tutor_id, calendar_id)
        for lesson_id in await self.lesson_repo.list_upcoming_ids(tutor_id):
            await self.outbox.enqueue(lesson_id, SyncLessonCalendar(tutor_id=tutor_id))
