from datetime import datetime
from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.core.db.session import get_session, get_uow
from lumen.core.db.uow import UnitOfWork
from lumen.core.google.deps import GoogleClientDep
from lumen.core.outbox.deps import OutboxDep
from lumen.core.usecase import UseCase
from lumen.identity.presentation.api import GetGoogleAccessTokenUseCaseDep, TutorProfileUseCaseDep
from lumen.scheduling.application.calendar import LessonCalendarQueue
from lumen.scheduling.application.dto import (
    BillableLesson,
    ChangeLessonStatusCommand,
    CreateLessonCommand,
    LessonParticipant,
    SetLessonAttendanceCommand,
    UpdateLessonCommand,
)
from lumen.scheduling.application.meeting import Meeting, MeetingProvider
from lumen.scheduling.application.usecases import (
    ChangeLessonStatusUseCase,
    CreateLessonUseCase,
    CreateMeetingUseCase,
    DeleteLessonUseCase,
    GetBillableLessonsUseCase,
    GetLessonAttendanceUseCase,
    GetLessonsUseCase,
    GetLessonUseCase,
    ResetLessonAttendanceUseCase,
    SetLessonAttendanceUseCase,
    UpdateLessonUseCase,
)
from lumen.scheduling.domain.entities import Lesson, LessonStatus
from lumen.scheduling.domain.interfaces.repositories import (
    CalendarSyncRepository,
    LessonAttendanceRepository,
    LessonRepository,
)
from lumen.scheduling.infrastructure.db.repositories import (
    SqlAlchemyCalendarSyncRepository,
    SqlAlchemyLessonAttendanceRepository,
    SqlAlchemyLessonRepository,
)
from lumen.scheduling.infrastructure.meetings import GoogleMeetProvider
from lumen.shared.domain.ids import LessonId, TutorStudentId, UserId, WorkspaceId
from lumen.workspace.presentation.api import GetWorkspaceUseCaseDep, WorkspaceMembersUseCaseDep

UowDep = Annotated[UnitOfWork, Depends(get_uow)]
SessionDep = Annotated[AsyncSession, Depends(get_session)]


def get_lesson_repository(session: SessionDep) -> LessonRepository:
    return SqlAlchemyLessonRepository(session)


LessonRepositoryDep = Annotated[LessonRepository, Depends(get_lesson_repository)]


def get_lesson_attendance_repository(session: SessionDep) -> LessonAttendanceRepository:
    return SqlAlchemyLessonAttendanceRepository(session)


LessonAttendanceRepositoryDep = Annotated[
    LessonAttendanceRepository, Depends(get_lesson_attendance_repository)
]


def get_calendar_sync_repository(session: SessionDep) -> CalendarSyncRepository:
    return SqlAlchemyCalendarSyncRepository(session)


CalendarSyncRepositoryDep = Annotated[CalendarSyncRepository, Depends(get_calendar_sync_repository)]


def get_lesson_calendar_queue(
    calendar_sync_repo: CalendarSyncRepositoryDep, outbox: OutboxDep
) -> LessonCalendarQueue:
    return LessonCalendarQueue(calendar_sync_repo, outbox)


LessonCalendarQueueDep = Annotated[LessonCalendarQueue, Depends(get_lesson_calendar_queue)]


def get_meeting_provider(google: GoogleClientDep) -> MeetingProvider:
    return GoogleMeetProvider(google)


MeetingProviderDep = Annotated[MeetingProvider, Depends(get_meeting_provider)]


def get_create_lesson_use_case(
    uow: UowDep,
    lesson_repo: LessonRepositoryDep,
    calendar_queue: LessonCalendarQueueDep,
    get_workspace: GetWorkspaceUseCaseDep,
    get_profile: TutorProfileUseCaseDep,
) -> CreateLessonUseCase:
    return CreateLessonUseCase(uow, lesson_repo, calendar_queue, get_workspace, get_profile)


CreateLessonUseCaseDep = Annotated[
    UseCase[[UserId, CreateLessonCommand], Lesson],
    Depends(get_create_lesson_use_case),
]


def get_create_meeting_use_case(
    uow: UowDep,
    get_google_access_token: GetGoogleAccessTokenUseCaseDep,
    meeting_provider: MeetingProviderDep,
) -> CreateMeetingUseCase:
    return CreateMeetingUseCase(uow, get_google_access_token, meeting_provider)


CreateMeetingUseCaseDep = Annotated[
    UseCase[[UserId], Meeting],
    Depends(get_create_meeting_use_case),
]


def get_lessons_use_case(lesson_repo: LessonRepositoryDep) -> GetLessonsUseCase:
    return GetLessonsUseCase(lesson_repo)


GetLessonsUseCaseDep = Annotated[
    UseCase[[UserId, datetime, datetime, LessonStatus | None, WorkspaceId | None], list[Lesson]],
    Depends(get_lessons_use_case),
]


def get_lesson_use_case(lesson_repo: LessonRepositoryDep) -> GetLessonUseCase:
    return GetLessonUseCase(lesson_repo)


GetLessonUseCaseDep = Annotated[
    UseCase[[UserId, LessonId], Lesson],
    Depends(get_lesson_use_case),
]


def get_update_lesson_use_case(
    uow: UowDep,
    lesson_repo: LessonRepositoryDep,
    calendar_queue: LessonCalendarQueueDep,
    get_workspace: GetWorkspaceUseCaseDep,
) -> UpdateLessonUseCase:
    return UpdateLessonUseCase(uow, lesson_repo, calendar_queue, get_workspace)


UpdateLessonUseCaseDep = Annotated[
    UseCase[[UserId, LessonId, UpdateLessonCommand], Lesson],
    Depends(get_update_lesson_use_case),
]


def get_delete_lesson_use_case(
    uow: UowDep, lesson_repo: LessonRepositoryDep, calendar_queue: LessonCalendarQueueDep
) -> DeleteLessonUseCase:
    return DeleteLessonUseCase(uow, lesson_repo, calendar_queue)


DeleteLessonUseCaseDep = Annotated[
    UseCase[[UserId, LessonId], None],
    Depends(get_delete_lesson_use_case),
]


def get_change_lesson_status_use_case(
    uow: UowDep, lesson_repo: LessonRepositoryDep, calendar_queue: LessonCalendarQueueDep
) -> ChangeLessonStatusUseCase:
    return ChangeLessonStatusUseCase(uow, lesson_repo, calendar_queue)


ChangeLessonStatusUseCaseDep = Annotated[
    UseCase[[UserId, LessonId, ChangeLessonStatusCommand], Lesson],
    Depends(get_change_lesson_status_use_case),
]


def get_lesson_attendance_use_case(
    lesson_repo: LessonRepositoryDep,
    attendance_repo: LessonAttendanceRepositoryDep,
    get_members: WorkspaceMembersUseCaseDep,
) -> GetLessonAttendanceUseCase:
    return GetLessonAttendanceUseCase(lesson_repo, attendance_repo, get_members)


GetLessonAttendanceUseCaseDep = Annotated[
    UseCase[[UserId, LessonId], list[LessonParticipant]],
    Depends(get_lesson_attendance_use_case),
]


def get_set_lesson_attendance_use_case(
    uow: UowDep,
    lesson_repo: LessonRepositoryDep,
    attendance_repo: LessonAttendanceRepositoryDep,
    get_members: WorkspaceMembersUseCaseDep,
) -> SetLessonAttendanceUseCase:
    return SetLessonAttendanceUseCase(uow, lesson_repo, attendance_repo, get_members)


SetLessonAttendanceUseCaseDep = Annotated[
    UseCase[[UserId, LessonId, TutorStudentId, SetLessonAttendanceCommand], LessonParticipant],
    Depends(get_set_lesson_attendance_use_case),
]


def get_reset_lesson_attendance_use_case(
    uow: UowDep,
    lesson_repo: LessonRepositoryDep,
    attendance_repo: LessonAttendanceRepositoryDep,
) -> ResetLessonAttendanceUseCase:
    return ResetLessonAttendanceUseCase(uow, lesson_repo, attendance_repo)


ResetLessonAttendanceUseCaseDep = Annotated[
    UseCase[[UserId, LessonId, TutorStudentId], None],
    Depends(get_reset_lesson_attendance_use_case),
]


def get_billable_lessons_use_case(
    lesson_repo: LessonRepositoryDep, attendance_repo: LessonAttendanceRepositoryDep
) -> GetBillableLessonsUseCase:
    return GetBillableLessonsUseCase(lesson_repo, attendance_repo)


BillableLessonsUseCaseDep = Annotated[
    UseCase[[UserId], list[BillableLesson]],
    Depends(get_billable_lessons_use_case),
]
