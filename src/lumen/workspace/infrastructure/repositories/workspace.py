from typing import Any

from sqlalchemy import ColumnElement, delete, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.core.db.mapper import BaseMapper
from lumen.shared.domain.ids import MaterialId, TutorStudentId, UserId, WorkspaceId
from lumen.shared.domain.value_objects import Money
from lumen.workspace.domain.ports import (
    WorkspaceMaterialRepository,
    WorkspaceMembershipRepository,
    WorkspaceRepository,
)
from lumen.workspace.domain.workspace import (
    Workspace,
    WorkspaceMaterial,
    WorkspaceMembership,
    WorkspaceStatus,
)
from lumen.workspace.infrastructure.models.workspace import (
    WorkspaceMaterialModel,
    WorkspaceMembershipModel,
    WorkspaceModel,
)


class WorkspaceMapper(BaseMapper[Workspace, WorkspaceModel]):
    def __init__(self) -> None:
        super().__init__(Workspace, WorkspaceModel)

    def to_domain(self, model: WorkspaceModel) -> Workspace:
        return Workspace(
            id=model.id,
            tutor_id=model.tutor_id,
            name=model.name,
            description=model.description,
            lesson_price=Money.of(model.lesson_price, model.currency),
            status=WorkspaceStatus(model.status),
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    def to_dict(self, entity: Workspace) -> dict[str, Any]:
        price = entity.lesson_price
        return super().to_dict(entity) | {
            "lesson_price": price.amount if price else None,
            "currency": price.currency if price else None,
            "status": entity.status.value,
        }


workspace_mapper = WorkspaceMapper()
membership_mapper = BaseMapper(WorkspaceMembership, WorkspaceMembershipModel)
workspace_material_mapper = BaseMapper(WorkspaceMaterial, WorkspaceMaterialModel)


def _filters(ids: list[WorkspaceId], status: WorkspaceStatus | None) -> list[ColumnElement[bool]]:
    filters: list[ColumnElement[bool]] = [WorkspaceModel.id.in_(ids)]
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

    async def list_by_ids(
        self, ids: list[WorkspaceId], status: WorkspaceStatus | None, limit: int, offset: int
    ) -> list[Workspace]:
        if not ids:
            return []
        models = (
            (
                await self.session.execute(
                    select(WorkspaceModel)
                    .where(*_filters(ids, status))
                    .order_by(WorkspaceModel.created_at.desc())
                    .limit(limit)
                    .offset(offset)
                )
            )
            .scalars()
            .all()
        )
        return [workspace_mapper.to_domain(model) for model in models]

    async def count_by_ids(self, ids: list[WorkspaceId], status: WorkspaceStatus | None) -> int:
        if not ids:
            return 0
        return (
            await self.session.execute(
                select(func.count()).select_from(WorkspaceModel).where(*_filters(ids, status))
            )
        ).scalar_one()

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

    async def get_workspace_ids_by_members(
        self, tutor_student_ids: list[TutorStudentId]
    ) -> list[WorkspaceId]:
        if not tutor_student_ids:
            return []
        ids = (
            (
                await self.session.execute(
                    select(WorkspaceMembershipModel.workspace_id)
                    .where(
                        WorkspaceMembershipModel.tutor_student_id.in_(tutor_student_ids),
                        WorkspaceMembershipModel.removed_at.is_(None),
                    )
                    .distinct()
                )
            )
            .scalars()
            .all()
        )
        return [WorkspaceId(id) for id in ids]


class SqlAlchemyWorkspaceMembershipRepository(WorkspaceMembershipRepository):
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, membership: WorkspaceMembership) -> None:
        await self.session.execute(
            insert(WorkspaceMembershipModel).values(**membership_mapper.to_dict(membership))
        )

    async def update(self, membership: WorkspaceMembership) -> None:
        values = membership_mapper.to_dict(membership)
        await self.session.execute(
            update(WorkspaceMembershipModel)
            .where(WorkspaceMembershipModel.id == values.pop("id"))
            .values(**values)
        )

    async def get_active(
        self, workspace_id: WorkspaceId, tutor_student_id: TutorStudentId
    ) -> WorkspaceMembership | None:
        model = (
            await self.session.execute(
                select(WorkspaceMembershipModel).where(
                    WorkspaceMembershipModel.workspace_id == workspace_id,
                    WorkspaceMembershipModel.tutor_student_id == tutor_student_id,
                    WorkspaceMembershipModel.removed_at.is_(None),
                )
            )
        ).scalar_one_or_none()
        return membership_mapper.to_domain(model) if model else None

    async def find_active_among(
        self, workspace_id: WorkspaceId, tutor_student_ids: list[TutorStudentId]
    ) -> WorkspaceMembership | None:
        if not tutor_student_ids:
            return None
        model = (
            (
                await self.session.execute(
                    select(WorkspaceMembershipModel).where(
                        WorkspaceMembershipModel.workspace_id == workspace_id,
                        WorkspaceMembershipModel.tutor_student_id.in_(tutor_student_ids),
                        WorkspaceMembershipModel.removed_at.is_(None),
                    )
                )
            )
            .scalars()
            .first()
        )
        return membership_mapper.to_domain(model) if model else None

    async def list_active(self, workspace_id: WorkspaceId) -> list[WorkspaceMembership]:
        models = (
            (
                await self.session.execute(
                    select(WorkspaceMembershipModel)
                    .where(
                        WorkspaceMembershipModel.workspace_id == workspace_id,
                        WorkspaceMembershipModel.removed_at.is_(None),
                    )
                    .order_by(WorkspaceMembershipModel.added_at.asc())
                )
            )
            .scalars()
            .all()
        )
        return [membership_mapper.to_domain(model) for model in models]

    async def list_by_tutor(self, tutor_id: UserId) -> list[WorkspaceMembership]:
        models = (
            (
                await self.session.execute(
                    select(WorkspaceMembershipModel)
                    .join(
                        WorkspaceModel, WorkspaceModel.id == WorkspaceMembershipModel.workspace_id
                    )
                    .where(WorkspaceModel.tutor_id == tutor_id)
                    .order_by(WorkspaceMembershipModel.added_at.asc())
                )
            )
            .scalars()
            .all()
        )
        return [membership_mapper.to_domain(model) for model in models]


class SqlAlchemyWorkspaceMaterialRepository(WorkspaceMaterialRepository):
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, attachment: WorkspaceMaterial) -> None:
        await self.session.execute(
            insert(WorkspaceMaterialModel).values(**workspace_material_mapper.to_dict(attachment))
        )

    async def exists(self, workspace_id: WorkspaceId, material_id: MaterialId) -> bool:
        found = (
            await self.session.execute(
                select(WorkspaceMaterialModel.material_id).where(
                    WorkspaceMaterialModel.workspace_id == workspace_id,
                    WorkspaceMaterialModel.material_id == material_id,
                )
            )
        ).scalar_one_or_none()
        return found is not None

    async def list_by_workspace(
        self, workspace_id: WorkspaceId, limit: int, offset: int
    ) -> list[WorkspaceMaterial]:
        models = (
            (
                await self.session.execute(
                    select(WorkspaceMaterialModel)
                    .where(WorkspaceMaterialModel.workspace_id == workspace_id)
                    .order_by(WorkspaceMaterialModel.attached_at.desc())
                    .limit(limit)
                    .offset(offset)
                )
            )
            .scalars()
            .all()
        )
        return [workspace_material_mapper.to_domain(model) for model in models]

    async def count_by_workspace(self, workspace_id: WorkspaceId) -> int:
        return (
            await self.session.execute(
                select(func.count())
                .select_from(WorkspaceMaterialModel)
                .where(WorkspaceMaterialModel.workspace_id == workspace_id)
            )
        ).scalar_one()

    async def delete(self, workspace_id: WorkspaceId, material_id: MaterialId) -> None:
        await self.session.execute(
            delete(WorkspaceMaterialModel).where(
                WorkspaceMaterialModel.workspace_id == workspace_id,
                WorkspaceMaterialModel.material_id == material_id,
            )
        )
