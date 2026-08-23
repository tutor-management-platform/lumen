from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.core.db.session import get_session, get_uow
from lumen.core.db.uow import UnitOfWork
from lumen.homework.application.use_cases.create_homework import CreateHomeworkUseCase
from lumen.homework.application.use_cases.delete_homework import DeleteHomeworkUseCase
from lumen.homework.application.use_cases.get_homeworks import GetHomeworksUseCase
from lumen.homework.application.use_cases.update_homework import UpdateHomeworkUseCase
from lumen.homework.domain.repositories import HomeworkRepository
from lumen.homework.infrastructure.db.repositories.homework import SQLAlchemyHomeworkRepository
from lumen.student.domain.interfaces.repositories.tutor_student_repo import TutorStudentRepository
from lumen.student.infrastructure.db.repositories.tutor_student_repo import SqlAlchemyTutorStudentRepository


SessionDep = Annotated[AsyncSession, Depends(get_session)]

async def get_homework_repository(session: SessionDep) -> HomeworkRepository:
    return SQLAlchemyHomeworkRepository(session)

HomeworkRepositoryDep = Annotated[HomeworkRepository, Depends(get_homework_repository)]

async def get_tutor_student_repository(session: SessionDep) -> TutorStudentRepository:
    return SqlAlchemyTutorStudentRepository(session)

TutorStudentRepositoryDep = Annotated[TutorStudentRepository, Depends(get_tutor_student_repository)]

UnitOfWorkDep = Annotated[UnitOfWork, Depends(get_uow)]


def get_create_homework_use_case(
    homework_repo: HomeworkRepositoryDep,
    student_repo: TutorStudentRepositoryDep,
    uow: UnitOfWorkDep,
) -> CreateHomeworkUseCase:
    return CreateHomeworkUseCase(homework_repo, student_repo, uow)

CreateHomeworkUseCaseDep = Annotated[CreateHomeworkUseCase, Depends(get_create_homework_use_case)]


def get_update_homework_use_case(
    homework_repo: HomeworkRepositoryDep,
    uow: UnitOfWorkDep,
) -> UpdateHomeworkUseCase:
    return UpdateHomeworkUseCase(homework_repo, uow)

UpdateHomeworkUseCaseDep = Annotated[UpdateHomeworkUseCase, Depends(get_update_homework_use_case)]


def get_delete_homework_use_case(
    homework_repo: HomeworkRepositoryDep,
    uow: UnitOfWorkDep,
) -> DeleteHomeworkUseCase:
    return DeleteHomeworkUseCase(homework_repo, uow)

DeleteHomeworkUseCaseDep = Annotated[DeleteHomeworkUseCase, Depends(get_delete_homework_use_case)]


def get_get_homeworks_use_case(
    homework_repo: HomeworkRepositoryDep,
    uow: UnitOfWorkDep,
) -> GetHomeworksUseCase:
    return GetHomeworksUseCase(uow, homework_repo)

GetHomeworksUseCaseDep = Annotated[GetHomeworksUseCase, Depends(get_get_homeworks_use_case)]
