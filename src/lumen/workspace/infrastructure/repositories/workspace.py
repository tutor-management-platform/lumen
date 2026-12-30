from typing import Any

from sqlalchemy import Select, delete, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.core.db.mapper import BaseMapper
from lumen.core.db.pagination import fetch_page
from lumen.shared.domain.ids import MaterialId, TutorStudentId, UserId, WorkspaceId
from lumen.shared.domain.value_objects import Money
from lumen.shared.errors import ResourceNotFoundError
from lumen.shared.pagination import Page, PageRequest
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
from lumen.workspace.infrastructure.models import (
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


def attended_workspaces(tutor_student_ids: list[TutorStudentId]) -> Select[tuple[WorkspaceId]]:
    return select(WorkspaceMembershipModel.workspace_id).where(
        WorkspaceMembershipModel.tutor_student_id.in_(tutor_student_ids),
        WorkspaceMembershipModel.removed_at.is_(None),
    )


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

    async def get_for_tutor(self, tutor_id: UserId, workspace_id: WorkspaceId) -> Workspace:
        model = await self.session.scalar(
            select(WorkspaceModel).where(
                WorkspaceModel.id == workspace_id, WorkspaceModel.tutor_id == tutor_id
            )
        )
        if model is None:
            raise ResourceNotFoundError("Workspace", workspace_id)
        return workspace_mapper.to_domain(model)

    async def get_for_student(
        self, tutor_student_ids: list[TutorStudentId], workspace_id: WorkspaceId
    ) -> Workspace:
        model = await self.session.scalar(
            select(WorkspaceModel).where(
                WorkspaceModel.id == workspace_id,
                WorkspaceModel.id.in_(attended_workspaces(tutor_student_ids)),
            )
        )
        if model is None:
            raise ResourceNotFoundError("Workspace", workspace_id)
        return workspace_mapper.to_domain(model)

    async def list_for_tutor(
        self, tutor_id: UserId, status: WorkspaceStatus | None, page: PageRequest
    ) -> Page[Workspace]:
        query = select(WorkspaceModel).where(WorkspaceModel.tutor_id == tutor_id)
        if status is not None:
            query = query.where(WorkspaceModel.status == status.value)
        query = query.order_by(WorkspaceModel.created_at.desc(), WorkspaceModel.id.desc())
        return await fetch_page(self.session, query, page, workspace_mapper.to_domain)

    async def list_for_student(
        self,
        tutor_student_ids: list[TutorStudentId],
        status: WorkspaceStatus | None,
        page: PageRequest,
    ) -> Page[Workspace]:
        query = select(WorkspaceModel).where(
            WorkspaceModel.id.in_(attended_workspaces(tutor_student_ids))
        )
        if status is not None:
            query = query.where(WorkspaceModel.status == status.value)
        query = query.order_by(WorkspaceModel.created_at.desc(), WorkspaceModel.id.desc())
        return await fetch_page(self.session, query, page, workspace_mapper.to_domain)

    async def list_active_ids_for_student(
        self, tutor_student_ids: list[TutorStudentId]
    ) -> list[WorkspaceId]:
        return list(
            (
                await self.session.execute(
                    select(WorkspaceModel.id).where(
                        WorkspaceModel.id.in_(attended_workspaces(tutor_student_ids)),
                        WorkspaceModel.status == WorkspaceStatus.ACTIVE.value,
                    )
                )
            ).scalars()
        )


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

    async def list_by_workspace(self, workspace_id: WorkspaceId) -> list[WorkspaceMembership]:
        models = (
            (
                await self.session.execute(
                    select(WorkspaceMembershipModel)
                    .where(WorkspaceMembershipModel.workspace_id == workspace_id)
                    .order_by(WorkspaceMembershipModel.added_at.asc())
                )
            )
            .scalars()
            .all()
        )
        return [membership_mapper.to_domain(model) for model in models]

    async def list_for_tutor(self, tutor_id: UserId) -> list[WorkspaceMembership]:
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

    async def list_for_tutor_students(
        self, tutor_student_ids: list[TutorStudentId]
    ) -> list[WorkspaceMembership]:
        models = (
            (
                await self.session.execute(
                    select(WorkspaceMembershipModel)
                    .where(WorkspaceMembershipModel.tutor_student_id.in_(tutor_student_ids))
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
        self, workspace_id: WorkspaceId, page: PageRequest
    ) -> Page[WorkspaceMaterial]:
        query = (
            select(WorkspaceMaterialModel)
            .where(WorkspaceMaterialModel.workspace_id == workspace_id)
            .order_by(
                WorkspaceMaterialModel.attached_at.desc(), WorkspaceMaterialModel.material_id.desc()
            )
        )
        return await fetch_page(self.session, query, page, workspace_material_mapper.to_domain)

    async def delete(self, workspace_id: WorkspaceId, material_id: MaterialId) -> None:
        await self.session.execute(
            delete(WorkspaceMaterialModel).where(
                WorkspaceMaterialModel.workspace_id == workspace_id,
                WorkspaceMaterialModel.material_id == material_id,
            )
        )
