from lumen.core.config import Settings
from lumen.core.db.uow import UnitOfWork
from lumen.core.google import GoogleClient
from lumen.core.outbox import OutboxHandler, OutboxMessage
from lumen.core.outbox.deps import get_outbox
from lumen.identity.application.integrations import GetProviderAccessTokenUseCase
from lumen.identity.application.oauth import IntegrationPermissionsChanged
from lumen.identity.domain.oauth import OAuthProvider
from lumen.identity.presentation.dependencies.adapters import (
    get_oauth_connection_repository,
    get_token_encryptor,
    get_user_repository,
)
from lumen.identity.presentation.dependencies.integrations import (
    get_google_calendar_token_use_case,
    get_integration_catalog,
)
from lumen.identity.presentation.dependencies.users import get_current_user_use_case
from lumen.scheduling.application.calendar import (
    SetUpCalendar,
    SetUpCalendarUseCase,
    SyncLessonCalendar,
    SyncLessonCalendarUseCase,
)
from lumen.scheduling.application.ports import CalendarProvider
from lumen.scheduling.infrastructure.google_calendar import GoogleCalendarProvider
from lumen.scheduling.presentation.dependencies import (
    get_calendar_sync_repository,
    get_lesson_repository,
)
from lumen.shared.domain.ids import LessonId, UserId
from lumen.workspace.presentation.dependencies.adapters import get_workspace_repository
from lumen.workspace.presentation.dependencies.workspace import get_workspace_use_case


def get_calendar_provider(google: GoogleClient) -> CalendarProvider:
    return GoogleCalendarProvider(google)


def get_calendar_token_use_case(
    uow: UnitOfWork, google: GoogleClient, settings: Settings
) -> GetProviderAccessTokenUseCase:
    return get_google_calendar_token_use_case(
        get_oauth_connection_repository(uow.session, get_token_encryptor(settings)),
        google,
        get_integration_catalog(settings),
    )


def get_sync_lesson_calendar_use_case(
    uow: UnitOfWork, google: GoogleClient, settings: Settings
) -> SyncLessonCalendarUseCase:
    return SyncLessonCalendarUseCase(
        uow,
        get_calendar_sync_repository(uow.session),
        get_lesson_repository(uow.session),
        get_outbox(uow.session),
        get_workspace_use_case(get_workspace_repository(uow.session)),
        get_calendar_token_use_case(uow, google, settings),
        get_calendar_provider(google),
    )


def get_set_up_calendar_use_case(
    uow: UnitOfWork, google: GoogleClient, settings: Settings
) -> SetUpCalendarUseCase:
    return SetUpCalendarUseCase(
        uow,
        get_calendar_sync_repository(uow.session),
        get_lesson_repository(uow.session),
        get_outbox(uow.session),
        get_calendar_token_use_case(uow, google, settings),
        get_current_user_use_case(get_user_repository(uow.session)),
        get_calendar_provider(google),
    )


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
