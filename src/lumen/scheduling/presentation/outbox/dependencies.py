from lumen.core.config import Settings
from lumen.core.db.uow import UnitOfWork
from lumen.core.google import GoogleClient
from lumen.core.outbox.deps import get_outbox
from lumen.identity.application.usecases.auth import GetGoogleAccessTokenUseCase
from lumen.identity.presentation.api.dependencies import (
    get_current_user_use_case,
    get_google_calendar_token_use_case,
    get_integration_catalog,
    get_oauth_connection_repository,
    get_provider_token_refresher,
    get_token_encryptor,
    get_user_repository,
)
from lumen.scheduling.application.calendar import CalendarProvider
from lumen.scheduling.application.usecases import SetUpCalendarUseCase, SyncLessonCalendarUseCase
from lumen.scheduling.infrastructure.calendar import GoogleCalendarProvider
from lumen.scheduling.presentation.api.dependencies import (
    get_calendar_sync_repository,
    get_lesson_repository,
)
from lumen.workspace.presentation.api.dependencies import (
    get_workspace_repository,
    get_workspace_use_case,
)


def get_calendar_provider(google: GoogleClient) -> CalendarProvider:
    return GoogleCalendarProvider(google)


def get_calendar_token_use_case(
    uow: UnitOfWork, google: GoogleClient, settings: Settings
) -> GetGoogleAccessTokenUseCase:
    return get_google_calendar_token_use_case(
        get_oauth_connection_repository(uow.session, get_token_encryptor(settings)),
        get_provider_token_refresher(google),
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
