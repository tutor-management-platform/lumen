from datetime import datetime
from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.core.db.session import get_session, get_uow
from lumen.core.db.uow import UnitOfWork
from lumen.core.google.deps import GoogleClientDep
from lumen.core.usecase import UseCase
from lumen.identity.presentation.api import GetGoogleAccessTokenUseCaseDep
from lumen.scheduling.application.dto import CreateLessonCommand, UpdateLessonCommand
from lumen.scheduling.application.meeting import Meeting, MeetingProvider
from lumen.scheduling.application.usecases import (
    CreateLessonUseCase,
    CreateMeetingUseCase,
    DeleteLessonUseCase,
    GetLessonsUseCase,
    GetLessonUseCase,
    UpdateLessonUseCase,
)
from lumen.scheduling.domain.entities import Lesson, LessonStatus
from lumen.scheduling.domain.interfaces.repositories import LessonRepository
from lumen.scheduling.infrastructure.db.repositories import SqlAlchemyLessonRepository
from lumen.scheduling.infrastructure.meetings import GoogleMeetProvider
from lumen.shared.domain.ids import LessonId, UserId, WorkspaceId
from lumen.workspace.presentation.api import GetWorkspaceUseCaseDep

UowDep = Annotated[UnitOfWork, Depends(get_uow)]
SessionDep = Annotated[AsyncSession, Depends(get_session)]


def get_lesson_repository(session: SessionDep) -> LessonRepository:
    return SqlAlchemyLessonRepository(session)


LessonRepositoryDep = Annotated[LessonRepository, Depends(get_lesson_repository)]


def get_meeting_provider(google: GoogleClientDep) -> MeetingProvider:
    return GoogleMeetProvider(google)


MeetingProviderDep = Annotated[MeetingProvider, Depends(get_meeting_provider)]


def get_create_lesson_use_case(
    uow: UowDep,
    lesson_repo: LessonRepositoryDep,
    get_workspace: GetWorkspaceUseCaseDep,
) -> CreateLessonUseCase:
    return CreateLessonUseCase(uow, lesson_repo, get_workspace)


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
    get_workspace: GetWorkspaceUseCaseDep,
) -> UpdateLessonUseCase:
    return UpdateLessonUseCase(uow, lesson_repo, get_workspace)


UpdateLessonUseCaseDep = Annotated[
    UseCase[[UserId, LessonId, UpdateLessonCommand], Lesson],
    Depends(get_update_lesson_use_case),
]


def get_delete_lesson_use_case(
    uow: UowDep, lesson_repo: LessonRepositoryDep
) -> DeleteLessonUseCase:
    return DeleteLessonUseCase(uow, lesson_repo)


DeleteLessonUseCaseDep = Annotated[
    UseCase[[UserId, LessonId], None],
    Depends(get_delete_lesson_use_case),
]
