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
from lumen.workspace.domain.interfaces.repositories.workspace_repo import WorkspaceRepository
from lumen.workspace.infrastructure.db.repositories.workspace_repo import (
    SqlAlchemyWorkspaceRepository,
)

SessionDep = Annotated[AsyncSession, Depends(get_session)]


async def get_homework_repository(session: SessionDep) -> HomeworkRepository:
    return SQLAlchemyHomeworkRepository(session)


HomeworkRepositoryDep = Annotated[HomeworkRepository, Depends(get_homework_repository)]


async def get_workspace_repository(session: SessionDep) -> WorkspaceRepository:
    return SqlAlchemyWorkspaceRepository(session)


WorkspaceRepositoryDep = Annotated[WorkspaceRepository, Depends(get_workspace_repository)]

UnitOfWorkDep = Annotated[UnitOfWork, Depends(get_uow)]


def get_create_homework_use_case(
    homework_repo: HomeworkRepositoryDep,
    workspace_repo: WorkspaceRepositoryDep,
    uow: UnitOfWorkDep,
) -> CreateHomeworkUseCase:
    return CreateHomeworkUseCase(homework_repo, workspace_repo, uow)


CreateHomeworkUseCaseDep = Annotated[CreateHomeworkUseCase, Depends(get_create_homework_use_case)]


def get_update_homework_use_case(
    homework_repo: HomeworkRepositoryDep,
    workspace_repo: WorkspaceRepositoryDep,
    uow: UnitOfWorkDep,
) -> UpdateHomeworkUseCase:
    return UpdateHomeworkUseCase(homework_repo, workspace_repo, uow)


UpdateHomeworkUseCaseDep = Annotated[UpdateHomeworkUseCase, Depends(get_update_homework_use_case)]


def get_delete_homework_use_case(
    homework_repo: HomeworkRepositoryDep,
    workspace_repo: WorkspaceRepositoryDep,
    uow: UnitOfWorkDep,
) -> DeleteHomeworkUseCase:
    return DeleteHomeworkUseCase(homework_repo, workspace_repo, uow)


DeleteHomeworkUseCaseDep = Annotated[DeleteHomeworkUseCase, Depends(get_delete_homework_use_case)]


def get_get_homeworks_use_case(
    homework_repo: HomeworkRepositoryDep,
    workspace_repo: WorkspaceRepositoryDep,
) -> GetHomeworksUseCase:
    return GetHomeworksUseCase(homework_repo, workspace_repo)


GetHomeworksUseCaseDep = Annotated[GetHomeworksUseCase, Depends(get_get_homeworks_use_case)]
