from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.core.db.session import get_session, get_uow
from lumen.core.db.uow import UnitOfWork
from lumen.core.schemas.pagination import PageRequest, PageResponse
from lumen.core.usecase import UseCase
from lumen.identity.presentation.api import IdentityQueryServiceDep
from lumen.shared.domain.ids import TutorId, TutorStudentId
from lumen.student.application.dto import AddStudentCommand, StudentEntry, UpdateStudentCommand
from lumen.student.application.usecases import (
    ActivateStudentUseCase,
    AddStudentToRosterUseCase,
    ArchiveStudentUseCase,
    GetStudentDetailUseCase,
    GetStudentDirectoryUseCase,
    UpdateStudentUseCase,
)
from lumen.student.domain.enums import StudentStatus
from lumen.student.domain.interfaces.repositories import TutorStudentRepository
from lumen.student.infrastructure.db.repositories import SqlAlchemyTutorStudentRepository

UowDep = Annotated[UnitOfWork, Depends(get_uow)]
SessionDep = Annotated[AsyncSession, Depends(get_session)]


def get_tutor_student_repository(session: SessionDep) -> TutorStudentRepository:
    return SqlAlchemyTutorStudentRepository(session)


TutorStudentRepositoryDep = Annotated[TutorStudentRepository, Depends(get_tutor_student_repository)]


def get_add_student_use_case(
    uow: UowDep,
    tutor_student_repo: TutorStudentRepositoryDep,
    identity_query_service: IdentityQueryServiceDep,
) -> AddStudentToRosterUseCase:
    return AddStudentToRosterUseCase(uow, tutor_student_repo, identity_query_service)


AddStudentUseCaseDep = Annotated[
    UseCase[[TutorId, AddStudentCommand], StudentEntry],
    Depends(get_add_student_use_case),
]


def get_student_directory_use_case(
    tutor_student_repo: TutorStudentRepositoryDep,
    identity_query_service: IdentityQueryServiceDep,
) -> GetStudentDirectoryUseCase:
    return GetStudentDirectoryUseCase(tutor_student_repo, identity_query_service)


StudentDirectoryUseCaseDep = Annotated[
    UseCase[[TutorId, StudentStatus | None, PageRequest], PageResponse[StudentEntry]],
    Depends(get_student_directory_use_case),
]


def get_student_detail_use_case(
    tutor_student_repo: TutorStudentRepositoryDep,
    identity_query_service: IdentityQueryServiceDep,
) -> GetStudentDetailUseCase:
    return GetStudentDetailUseCase(tutor_student_repo, identity_query_service)


StudentDetailUseCaseDep = Annotated[
    UseCase[[TutorId, TutorStudentId], StudentEntry],
    Depends(get_student_detail_use_case),
]


def get_update_student_use_case(
    uow: UowDep,
    tutor_student_repo: TutorStudentRepositoryDep,
) -> UpdateStudentUseCase:
    return UpdateStudentUseCase(uow, tutor_student_repo)


UpdateStudentUseCaseDep = Annotated[
    UseCase[[TutorId, TutorStudentId, UpdateStudentCommand], None],
    Depends(get_update_student_use_case),
]


def get_archive_student_use_case(
    uow: UowDep,
    tutor_student_repo: TutorStudentRepositoryDep,
) -> ArchiveStudentUseCase:
    return ArchiveStudentUseCase(uow, tutor_student_repo)


ArchiveStudentUseCaseDep = Annotated[
    UseCase[[TutorId, TutorStudentId], None],
    Depends(get_archive_student_use_case),
]


def get_activate_student_use_case(
    uow: UowDep,
    tutor_student_repo: TutorStudentRepositoryDep,
) -> ActivateStudentUseCase:
    return ActivateStudentUseCase(uow, tutor_student_repo)


ActivateStudentUseCaseDep = Annotated[
    UseCase[[TutorId, TutorStudentId], None],
    Depends(get_activate_student_use_case),
]
