from sqlalchemy import ColumnElement, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.shared.domain.ids import UserId, WorkspaceId
from lumen.workspace.domain.entities import Workspace
from lumen.workspace.domain.enums import WorkspaceStatus
from lumen.workspace.domain.interfaces.repositories import WorkspaceRepository
from lumen.workspace.infrastructure.db.mappers import workspace_mapper
from lumen.workspace.infrastructure.db.models import WorkspaceModel


def _filters(tutor_id: UserId, status: WorkspaceStatus | None) -> list[ColumnElement[bool]]:
    filters: list[ColumnElement[bool]] = [WorkspaceModel.tutor_id == tutor_id]
    if status is not None:
        filters.append(WorkspaceModel.status == status.value)
    return filters


class SqlAlchemyWorkspaceRepository(WorkspaceRepository):
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, workspace: Workspace) -> None:
        await self.session.execute(
            insert(WorkspaceModel).values(**workspace_mapper.to_dict(workspace))
        )

    async def update(self, workspace: Workspace) -> None:
        values = workspace_mapper.to_dict(workspace)
        await self.session.execute(
            update(WorkspaceModel).where(WorkspaceModel.id == values.pop("id")).values(**values)
        )

    async def get_by_id(self, workspace_id: WorkspaceId) -> Workspace | None:
        model = await self.session.get(WorkspaceModel, workspace_id)
        return workspace_mapper.to_domain(model) if model else None

    async def list_by_tutor(
        self, tutor_id: UserId, status: WorkspaceStatus | None, limit: int, offset: int
    ) -> list[Workspace]:
        models = (
            (
                await self.session.execute(
                    select(WorkspaceModel)
                    .where(*_filters(tutor_id, status))
                    .order_by(WorkspaceModel.created_at.desc())
                    .limit(limit)
                    .offset(offset)
                )
            )
            .scalars()
            .all()
        )
        return [workspace_mapper.to_domain(model) for model in models]

    async def get_workspace_ids_by_tutor(self, tutor_id: UserId) -> list[WorkspaceId]:
        ids = (
            (
                await self.session.execute(
                    select(WorkspaceModel.id).where(WorkspaceModel.tutor_id == tutor_id)
                )
            )
            .scalars()
            .all()
        )
        return [WorkspaceId(id) for id in ids]

    async def get_workspace_ids_by_student(self, student_id: UserId) -> list[WorkspaceId]:
        from lumen.student.infrastructure.db.models.tutor_student import TutorStudentModel
        from lumen.workspace.infrastructure.db.models.workspace import WorkspaceMembershipModel

        ids = (
            (
                await self.session.execute(
                    select(WorkspaceModel.id)
                    .join(
                        WorkspaceMembershipModel,
                        WorkspaceMembershipModel.workspace_id == WorkspaceModel.id,
                    )
                    .join(
                        TutorStudentModel,
                        TutorStudentModel.id == WorkspaceMembershipModel.tutor_student_id,
                    )
                    .where(
                        TutorStudentModel.student_id == student_id,
                        WorkspaceMembershipModel.removed_at.is_(None),
                    )
                )
            )
            .scalars()
            .all()
        )
        return [WorkspaceId(id) for id in ids]

    async def count_by_tutor(self, tutor_id: UserId, status: WorkspaceStatus | None) -> int:
        return (
            await self.session.execute(
                select(func.count()).select_from(WorkspaceModel).where(*_filters(tutor_id, status))
            )
        ).scalar_one()
