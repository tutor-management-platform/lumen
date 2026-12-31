from typing import Annotated

from fastapi import Depends

from lumen.core.deps import SessionDep, UowDep
from lumen.core.google.deps import GoogleClientDep
from lumen.core.outbox.deps import OutboxDep
from lumen.core.zoom.deps import ZoomClientDep
from lumen.identity.presentation import (
    GetCurrentUserUseCaseDep,
    GetGoogleAccessTokenUseCaseDep,
    GetTutorProfileUseCaseDep,
    GetZoomAccessTokenUseCaseDep,
)
from lumen.scheduling.application.attendance import (
    GetLessonAttendanceUseCase,
    ResetLessonAttendanceUseCase,
    SetLessonAttendanceUseCase,
)
from lumen.scheduling.application.billing import GetBillableLessonsUseCase
from lumen.scheduling.application.calendar import LessonCalendarQueue
from lumen.scheduling.application.lessons import (
    ChangeLessonStatusUseCase,
    CreateLessonUseCase,
    DeleteLessonUseCase,
    GetLessonsUseCase,
    GetLessonUseCase,
    UpdateLessonUseCase,
)
from lumen.scheduling.application.meetings import CreateMeetingUseCase
from lumen.scheduling.application.ports import MeetingProvider
from lumen.scheduling.application.series import (
    CreateLessonSeriesUseCase,
    DeleteFollowingLessonsUseCase,
    DeleteLessonSeriesUseCase,
    GetLessonSeriesUseCase,
    ListLessonSeriesUseCase,
    UpdateFollowingLessonsUseCase,
    UpdateLessonSeriesUseCase,
)
from lumen.scheduling.application.workspaces import (
    ArchiveWorkspaceWithLessonsUseCase,
    CountUpcomingLessonsUseCase,
    DeleteWorkspaceUseCase,
    GetWorkspaceDeletionUseCase,
    WorkspaceLessonService,
)
from lumen.scheduling.domain.lesson import MeetingPlatform
from lumen.scheduling.domain.ports import (
    CalendarSyncRepository,
    LessonAbsenceRepository,
    LessonRepository,
    LessonSeriesRepository,
)
from lumen.scheduling.infrastructure.meetings import GoogleMeetProvider, ZoomMeetingProvider
from lumen.scheduling.infrastructure.repositories.absence import SqlAlchemyLessonAbsenceRepository
from lumen.scheduling.infrastructure.repositories.calendar import SqlAlchemyCalendarSyncRepository
from lumen.scheduling.infrastructure.repositories.lesson import SqlAlchemyLessonRepository
from lumen.scheduling.infrastructure.repositories.series import SqlAlchemyLessonSeriesRepository
from lumen.scheduling.presentation.schemas import CreateMeetingRequest
from lumen.workspace.presentation import (
    ArchiveWorkspaceUseCaseDep,
    GetWorkspaceMembersUseCaseDep,
    GetWorkspaceUseCaseDep,
    WorkspaceServiceDep,
)


def get_lesson_repository(session: SessionDep) -> LessonRepository:
    return SqlAlchemyLessonRepository(session)


LessonRepositoryDep = Annotated[LessonRepository, Depends(get_lesson_repository)]


def get_lesson_series_repository(session: SessionDep) -> LessonSeriesRepository:
    return SqlAlchemyLessonSeriesRepository(session)


LessonSeriesRepositoryDep = Annotated[LessonSeriesRepository, Depends(get_lesson_series_repository)]


def get_lesson_absence_repository(session: SessionDep) -> LessonAbsenceRepository:
    return SqlAlchemyLessonAbsenceRepository(session)


LessonAbsenceRepositoryDep = Annotated[
    LessonAbsenceRepository, Depends(get_lesson_absence_repository)
]


def get_calendar_sync_repository(session: SessionDep) -> CalendarSyncRepository:
    return SqlAlchemyCalendarSyncRepository(session)


CalendarSyncRepositoryDep = Annotated[CalendarSyncRepository, Depends(get_calendar_sync_repository)]


def get_lesson_calendar_queue(
    calendar_sync_repo: CalendarSyncRepositoryDep, outbox: OutboxDep
) -> LessonCalendarQueue:
    return LessonCalendarQueue(calendar_sync_repo, outbox)


LessonCalendarQueueDep = Annotated[LessonCalendarQueue, Depends(get_lesson_calendar_queue)]


def get_meeting_platform(body: CreateMeetingRequest) -> MeetingPlatform:
    return body.platform


MeetingPlatformDep = Annotated[MeetingPlatform, Depends(get_meeting_platform)]


def get_google_meet_provider(google: GoogleClientDep) -> MeetingProvider:
    return GoogleMeetProvider(google)


def get_zoom_meeting_provider(zoom: ZoomClientDep) -> MeetingProvider:
    return ZoomMeetingProvider(zoom)


GoogleMeetProviderDep = Annotated[MeetingProvider, Depends(get_google_meet_provider)]
ZoomMeetingProviderDep = Annotated[MeetingProvider, Depends(get_zoom_meeting_provider)]


def get_create_lesson_use_case(
    uow: UowDep,
    lesson_repo: LessonRepositoryDep,
    calendar_queue: LessonCalendarQueueDep,
    get_workspace: GetWorkspaceUseCaseDep,
    get_profile: GetTutorProfileUseCaseDep,
) -> CreateLessonUseCase:
    return CreateLessonUseCase(uow, lesson_repo, calendar_queue, get_workspace, get_profile)


CreateLessonUseCaseDep = Annotated[CreateLessonUseCase, Depends(get_create_lesson_use_case)]


def get_create_lesson_series_use_case(
    uow: UowDep,
    lesson_repo: LessonRepositoryDep,
    series_repo: LessonSeriesRepositoryDep,
    calendar_queue: LessonCalendarQueueDep,
    get_user: GetCurrentUserUseCaseDep,
    get_workspace: GetWorkspaceUseCaseDep,
    get_profile: GetTutorProfileUseCaseDep,
) -> CreateLessonSeriesUseCase:
    return CreateLessonSeriesUseCase(
        uow, lesson_repo, series_repo, calendar_queue, get_user, get_workspace, get_profile
    )


CreateLessonSeriesUseCaseDep = Annotated[
    CreateLessonSeriesUseCase, Depends(get_create_lesson_series_use_case)
]


def get_list_lesson_series_use_case(
    series_repo: LessonSeriesRepositoryDep,
) -> ListLessonSeriesUseCase:
    return ListLessonSeriesUseCase(series_repo)


ListLessonSeriesUseCaseDep = Annotated[
    ListLessonSeriesUseCase, Depends(get_list_lesson_series_use_case)
]


def get_lesson_series_use_case(series_repo: LessonSeriesRepositoryDep) -> GetLessonSeriesUseCase:
    return GetLessonSeriesUseCase(series_repo)


GetLessonSeriesUseCaseDep = Annotated[GetLessonSeriesUseCase, Depends(get_lesson_series_use_case)]


def get_update_lesson_series_use_case(
    uow: UowDep,
    lesson_repo: LessonRepositoryDep,
    series_repo: LessonSeriesRepositoryDep,
    calendar_queue: LessonCalendarQueueDep,
    get_workspace: GetWorkspaceUseCaseDep,
) -> UpdateLessonSeriesUseCase:
    return UpdateLessonSeriesUseCase(uow, lesson_repo, series_repo, calendar_queue, get_workspace)


UpdateLessonSeriesUseCaseDep = Annotated[
    UpdateLessonSeriesUseCase, Depends(get_update_lesson_series_use_case)
]


def get_delete_lesson_series_use_case(
    uow: UowDep,
    lesson_repo: LessonRepositoryDep,
    series_repo: LessonSeriesRepositoryDep,
    calendar_queue: LessonCalendarQueueDep,
) -> DeleteLessonSeriesUseCase:
    return DeleteLessonSeriesUseCase(uow, lesson_repo, series_repo, calendar_queue)


DeleteLessonSeriesUseCaseDep = Annotated[
    DeleteLessonSeriesUseCase, Depends(get_delete_lesson_series_use_case)
]


def get_create_meeting_use_case(
    platform: MeetingPlatformDep,
    uow: UowDep,
    get_google_access_token: GetGoogleAccessTokenUseCaseDep,
    get_zoom_access_token: GetZoomAccessTokenUseCaseDep,
    google_meet: GoogleMeetProviderDep,
    zoom_meeting: ZoomMeetingProviderDep,
) -> CreateMeetingUseCase:
    match platform:
        case MeetingPlatform.GOOGLE_MEET:
            return CreateMeetingUseCase(uow, get_google_access_token, google_meet, platform)
        case MeetingPlatform.ZOOM:
            return CreateMeetingUseCase(uow, get_zoom_access_token, zoom_meeting, platform)


CreateMeetingUseCaseDep = Annotated[CreateMeetingUseCase, Depends(get_create_meeting_use_case)]


def get_lessons_use_case(lesson_repo: LessonRepositoryDep) -> GetLessonsUseCase:
    return GetLessonsUseCase(lesson_repo)


GetLessonsUseCaseDep = Annotated[GetLessonsUseCase, Depends(get_lessons_use_case)]


def get_lesson_use_case(lesson_repo: LessonRepositoryDep) -> GetLessonUseCase:
    return GetLessonUseCase(lesson_repo)


GetLessonUseCaseDep = Annotated[GetLessonUseCase, Depends(get_lesson_use_case)]


def get_update_lesson_use_case(
    uow: UowDep,
    lesson_repo: LessonRepositoryDep,
    calendar_queue: LessonCalendarQueueDep,
    get_workspace: GetWorkspaceUseCaseDep,
) -> UpdateLessonUseCase:
    return UpdateLessonUseCase(uow, lesson_repo, calendar_queue, get_workspace)


UpdateLessonUseCaseDep = Annotated[UpdateLessonUseCase, Depends(get_update_lesson_use_case)]


def get_delete_lesson_use_case(
    uow: UowDep,
    lesson_repo: LessonRepositoryDep,
    series_repo: LessonSeriesRepositoryDep,
    calendar_queue: LessonCalendarQueueDep,
) -> DeleteLessonUseCase:
    return DeleteLessonUseCase(uow, lesson_repo, series_repo, calendar_queue)


DeleteLessonUseCaseDep = Annotated[DeleteLessonUseCase, Depends(get_delete_lesson_use_case)]


def get_update_following_lessons_use_case(
    uow: UowDep,
    lesson_repo: LessonRepositoryDep,
    series_repo: LessonSeriesRepositoryDep,
    calendar_queue: LessonCalendarQueueDep,
    get_workspace: GetWorkspaceUseCaseDep,
) -> UpdateFollowingLessonsUseCase:
    return UpdateFollowingLessonsUseCase(
        uow, lesson_repo, series_repo, calendar_queue, get_workspace
    )


UpdateFollowingLessonsUseCaseDep = Annotated[
    UpdateFollowingLessonsUseCase, Depends(get_update_following_lessons_use_case)
]


def get_delete_following_lessons_use_case(
    uow: UowDep,
    lesson_repo: LessonRepositoryDep,
    series_repo: LessonSeriesRepositoryDep,
    calendar_queue: LessonCalendarQueueDep,
) -> DeleteFollowingLessonsUseCase:
    return DeleteFollowingLessonsUseCase(uow, lesson_repo, series_repo, calendar_queue)


DeleteFollowingLessonsUseCaseDep = Annotated[
    DeleteFollowingLessonsUseCase, Depends(get_delete_following_lessons_use_case)
]


def get_change_lesson_status_use_case(
    uow: UowDep,
    lesson_repo: LessonRepositoryDep,
    calendar_queue: LessonCalendarQueueDep,
    get_workspace: GetWorkspaceUseCaseDep,
) -> ChangeLessonStatusUseCase:
    return ChangeLessonStatusUseCase(uow, lesson_repo, calendar_queue, get_workspace)


ChangeLessonStatusUseCaseDep = Annotated[
    ChangeLessonStatusUseCase, Depends(get_change_lesson_status_use_case)
]


def get_lesson_attendance_use_case(
    lesson_repo: LessonRepositoryDep,
    absence_repo: LessonAbsenceRepositoryDep,
    get_members: GetWorkspaceMembersUseCaseDep,
) -> GetLessonAttendanceUseCase:
    return GetLessonAttendanceUseCase(lesson_repo, absence_repo, get_members)


GetLessonAttendanceUseCaseDep = Annotated[
    GetLessonAttendanceUseCase, Depends(get_lesson_attendance_use_case)
]


def get_set_lesson_attendance_use_case(
    uow: UowDep,
    lesson_repo: LessonRepositoryDep,
    absence_repo: LessonAbsenceRepositoryDep,
    get_members: GetWorkspaceMembersUseCaseDep,
) -> SetLessonAttendanceUseCase:
    return SetLessonAttendanceUseCase(uow, lesson_repo, absence_repo, get_members)


SetLessonAttendanceUseCaseDep = Annotated[
    SetLessonAttendanceUseCase, Depends(get_set_lesson_attendance_use_case)
]


def get_reset_lesson_attendance_use_case(
    uow: UowDep,
    lesson_repo: LessonRepositoryDep,
    absence_repo: LessonAbsenceRepositoryDep,
) -> ResetLessonAttendanceUseCase:
    return ResetLessonAttendanceUseCase(uow, lesson_repo, absence_repo)


ResetLessonAttendanceUseCaseDep = Annotated[
    ResetLessonAttendanceUseCase, Depends(get_reset_lesson_attendance_use_case)
]


def get_billable_lessons_use_case(
    lesson_repo: LessonRepositoryDep, absence_repo: LessonAbsenceRepositoryDep
) -> GetBillableLessonsUseCase:
    return GetBillableLessonsUseCase(lesson_repo, absence_repo)


GetBillableLessonsUseCaseDep = Annotated[
    GetBillableLessonsUseCase, Depends(get_billable_lessons_use_case)
]


def get_workspace_lesson_service(
    lesson_repo: LessonRepositoryDep,
    series_repo: LessonSeriesRepositoryDep,
    calendar_queue: LessonCalendarQueueDep,
) -> WorkspaceLessonService:
    return WorkspaceLessonService(lesson_repo, series_repo, calendar_queue)


WorkspaceLessonServiceDep = Annotated[WorkspaceLessonService, Depends(get_workspace_lesson_service)]


def get_count_upcoming_lessons_use_case(
    get_workspace: GetWorkspaceUseCaseDep, lesson_service: WorkspaceLessonServiceDep
) -> CountUpcomingLessonsUseCase:
    return CountUpcomingLessonsUseCase(get_workspace, lesson_service)


CountUpcomingLessonsUseCaseDep = Annotated[
    CountUpcomingLessonsUseCase, Depends(get_count_upcoming_lessons_use_case)
]


def get_archive_workspace_with_lessons_use_case(
    lesson_service: WorkspaceLessonServiceDep, archive_workspace: ArchiveWorkspaceUseCaseDep
) -> ArchiveWorkspaceWithLessonsUseCase:
    return ArchiveWorkspaceWithLessonsUseCase(lesson_service, archive_workspace)


ArchiveWorkspaceWithLessonsUseCaseDep = Annotated[
    ArchiveWorkspaceWithLessonsUseCase, Depends(get_archive_workspace_with_lessons_use_case)
]


def get_workspace_deletion_use_case(
    workspace_service: WorkspaceServiceDep, lesson_service: WorkspaceLessonServiceDep
) -> GetWorkspaceDeletionUseCase:
    return GetWorkspaceDeletionUseCase(workspace_service, lesson_service)


GetWorkspaceDeletionUseCaseDep = Annotated[
    GetWorkspaceDeletionUseCase, Depends(get_workspace_deletion_use_case)
]


def get_delete_workspace_use_case(
    uow: UowDep,
    lesson_service: WorkspaceLessonServiceDep,
    workspace_service: WorkspaceServiceDep,
) -> DeleteWorkspaceUseCase:
    return DeleteWorkspaceUseCase(uow, lesson_service, workspace_service)


DeleteWorkspaceUseCaseDep = Annotated[
    DeleteWorkspaceUseCase, Depends(get_delete_workspace_use_case)
]
