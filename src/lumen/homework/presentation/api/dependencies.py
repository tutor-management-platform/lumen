from typing import Annotated

from fastapi import Depends

from lumen.core.db.session import AsyncSessionDep
from lumen.core.db.uow import SQLAlchemyUnitOfWork, UnitOfWork
from lumen.homework.application.use_cases.create_homework import CreateHomeworkUseCase
from lumen.homework.application.use_cases.delete_homework import DeleteHomeworkUseCase
from lumen.homework.application.use_cases.update_homework import UpdateHomeworkUseCase
from lumen.homework.domain.repositories import HomeworkRepository
from lumen.homework.infrastructure.db.repositories.homework import SQLAlchemyHomeworkRepository
from lumen.student.domain.interfaces.repositories.tutor_student_repo import TutorStudentRepository
from lumen.student.infrastructure.db.repositories.tutor_student_repo import SQLAlchemyTutorStudentRepository


async def get_homework_repository(session: AsyncSessionDep) -> HomeworkRepository:
    return SQLAlchemyHomeworkRepository(session)

HomeworkRepositoryDep = Annotated[HomeworkRepository, Depends(get_homework_repository)]

async def get_tutor_student_repository(session: AsyncSessionDep) -> TutorStudentRepository:
    return SQLAlchemyTutorStudentRepository(session)

TutorStudentRepositoryDep = Annotated[TutorStudentRepository, Depends(get_tutor_student_repository)]

async def get_uow(session: AsyncSessionDep) -> UnitOfWork:
    return SQLAlchemyUnitOfWork(session)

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
