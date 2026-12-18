from lumen.core.config import Settings
from lumen.core.db.uow import UnitOfWork
from lumen.core.google import GoogleClient
from lumen.core.outbox import OutboxHandler, OutboxMessage
from lumen.core.outbox.deps import get_outbox
from lumen.identity.application.dto.integration import IntegrationPermissionsChanged
from lumen.identity.domain.enums import OAuthProvider
from lumen.scheduling.application.calendar import SetUpCalendar, SyncLessonCalendar
from lumen.scheduling.presentation.outbox.dependencies import (
    get_set_up_calendar_use_case,
    get_sync_lesson_calendar_use_case,
)
from lumen.shared.domain.ids import LessonId, UserId


def outbox_handlers(google: GoogleClient, settings: Settings) -> dict[str, OutboxHandler]:
    async def sync_lesson_calendar(uow: UnitOfWork, message: OutboxMessage) -> None:
        command = SyncLessonCalendar.model_validate(message.payload)
        use_case = get_sync_lesson_calendar_use_case(uow, google, settings)
        await use_case(command.tutor_id, LessonId(message.aggregate_id))

    async def set_up_calendar(uow: UnitOfWork, message: OutboxMessage) -> None:
        use_case = get_set_up_calendar_use_case(uow, google, settings)
        await use_case(UserId(message.aggregate_id))

    async def request_calendar_set_up(uow: UnitOfWork, message: OutboxMessage) -> None:
        event = IntegrationPermissionsChanged.model_validate(message.payload)
        if event.provider is OAuthProvider.GOOGLE:
            await get_outbox(uow.session).enqueue(message.aggregate_id, SetUpCalendar())

    return {
        SyncLessonCalendar.__name__: sync_lesson_calendar,
        SetUpCalendar.__name__: set_up_calendar,
        IntegrationPermissionsChanged.__name__: request_calendar_set_up,
    }
