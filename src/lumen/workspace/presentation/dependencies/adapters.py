from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.core.db.session import get_session, get_uow
from lumen.core.db.uow import UnitOfWork
from lumen.workspace.domain.ports import (
    HomeworkAttachmentRepository,
    HomeworkMaterialRepository,
    HomeworkRepository,
    HomeworkSubmissionRepository,
    WorkspaceMaterialRepository,
    WorkspaceMembershipRepository,
    WorkspaceRepository,
)
from lumen.workspace.infrastructure.repositories.homework import (
    SqlAlchemyHomeworkAttachmentRepository,
    SqlAlchemyHomeworkMaterialRepository,
    SQLAlchemyHomeworkRepository,
)
from lumen.workspace.infrastructure.repositories.submission import (
    SqlAlchemyHomeworkSubmissionRepository,
)
from lumen.workspace.infrastructure.repositories.workspace import (
    SqlAlchemyWorkspaceMaterialRepository,
    SqlAlchemyWorkspaceMembershipRepository,
    SqlAlchemyWorkspaceRepository,
)

UowDep = Annotated[UnitOfWork, Depends(get_uow)]
SessionDep = Annotated[AsyncSession, Depends(get_session)]


def get_workspace_repository(session: SessionDep) -> WorkspaceRepository:
    return SqlAlchemyWorkspaceRepository(session)


def get_membership_repository(session: SessionDep) -> WorkspaceMembershipRepository:
    return SqlAlchemyWorkspaceMembershipRepository(session)


def get_workspace_material_repository(session: SessionDep) -> WorkspaceMaterialRepository:
    return SqlAlchemyWorkspaceMaterialRepository(session)


def get_homework_repository(session: SessionDep) -> HomeworkRepository:
    return SQLAlchemyHomeworkRepository(session)


WorkspaceRepositoryDep = Annotated[WorkspaceRepository, Depends(get_workspace_repository)]
MembershipRepositoryDep = Annotated[
    WorkspaceMembershipRepository, Depends(get_membership_repository)
]
WorkspaceMaterialRepositoryDep = Annotated[
    WorkspaceMaterialRepository, Depends(get_workspace_material_repository)
]
HomeworkRepositoryDep = Annotated[HomeworkRepository, Depends(get_homework_repository)]


def get_homework_submission_repository(session: SessionDep) -> HomeworkSubmissionRepository:
    return SqlAlchemyHomeworkSubmissionRepository(session)


HomeworkSubmissionRepositoryDep = Annotated[
    HomeworkSubmissionRepository, Depends(get_homework_submission_repository)
]


def get_homework_attachment_repository(session: SessionDep) -> HomeworkAttachmentRepository:
    return SqlAlchemyHomeworkAttachmentRepository(session)


def get_homework_material_repository(session: SessionDep) -> HomeworkMaterialRepository:
    return SqlAlchemyHomeworkMaterialRepository(session)


HomeworkAttachmentRepositoryDep = Annotated[
    HomeworkAttachmentRepository, Depends(get_homework_attachment_repository)
]
HomeworkMaterialRepositoryDep = Annotated[
    HomeworkMaterialRepository, Depends(get_homework_material_repository)
]
