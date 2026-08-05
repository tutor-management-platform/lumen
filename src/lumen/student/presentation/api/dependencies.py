from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.core.db.session import get_session
from lumen.identity.presentation.api import IdentityQueryServiceDep
from lumen.student.application.services import StudentRosterQueryService
from lumen.student.application.usecases import (
    ActivateStudentUseCase,
    AddStudentToRosterUseCase,
    ArchiveStudentUseCase,
    GetStudentDetailUseCase,
    GetStudentDirectoryUseCase,
    UpdateStudentUseCase,
)
from lumen.student.domain.interfaces.repositories import TutorStudentRepository
from lumen.student.infrastructure.db.repositories import SqlAlchemyTutorStudentRepository

SessionDep = Annotated[AsyncSession, Depends(get_session)]


def get_tutor_student_repository(session: SessionDep) -> TutorStudentRepository:
    return SqlAlchemyTutorStudentRepository(session)


TutorStudentRepositoryDep = Annotated[TutorStudentRepository, Depends(get_tutor_student_repository)]


def get_student_roster_query_service(
    tutor_student_repo: TutorStudentRepositoryDep,
) -> StudentRosterQueryService:
    return StudentRosterQueryService(tutor_student_repo)


StudentRosterQueryServiceDep = Annotated[
    StudentRosterQueryService, Depends(get_student_roster_query_service)
]


def get_add_student_use_case(
    tutor_student_repo: TutorStudentRepositoryDep,
    identity_query_service: IdentityQueryServiceDep,
) -> AddStudentToRosterUseCase:
    return AddStudentToRosterUseCase(tutor_student_repo, identity_query_service)


def get_student_directory_use_case(
    tutor_student_repo: TutorStudentRepositoryDep,
    identity_query_service: IdentityQueryServiceDep,
) -> GetStudentDirectoryUseCase:
    return GetStudentDirectoryUseCase(tutor_student_repo, identity_query_service)


def get_student_detail_use_case(
    tutor_student_repo: TutorStudentRepositoryDep,
    identity_query_service: IdentityQueryServiceDep,
) -> GetStudentDetailUseCase:
    return GetStudentDetailUseCase(tutor_student_repo, identity_query_service)


def get_update_student_use_case(
    tutor_student_repo: TutorStudentRepositoryDep,
) -> UpdateStudentUseCase:
    return UpdateStudentUseCase(tutor_student_repo)


def get_archive_student_use_case(
    tutor_student_repo: TutorStudentRepositoryDep,
) -> ArchiveStudentUseCase:
    return ArchiveStudentUseCase(tutor_student_repo)


def get_activate_student_use_case(
    tutor_student_repo: TutorStudentRepositoryDep,
) -> ActivateStudentUseCase:
    return ActivateStudentUseCase(tutor_student_repo)
