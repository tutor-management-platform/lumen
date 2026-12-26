from dataclasses import dataclass

from pydantic import AwareDatetime, BaseModel

from lumen.core.db.uow import UnitOfWork
from lumen.material.application.materials import (
    GetMaterialsByIdsUseCase,
    GetMaterialUseCase,
    MaterialSummary,
)
from lumen.shared.domain.ids import MaterialId, UserId, WorkspaceId
from lumen.shared.errors import InvalidStateError, ResourceAlreadyExistsError
from lumen.shared.pagination import Page, PageRequest
from lumen.workspace.domain.ports import WorkspaceMaterialRepository, WorkspaceRepository
from lumen.workspace.domain.workspace import WorkspaceMaterial


class WorkspaceMaterialEntry(BaseModel):
    material: MaterialSummary
    attached_at: AwareDatetime


@dataclass(frozen=True, slots=True)
class AttachMaterialToWorkspaceUseCase:
    uow: UnitOfWork
    workspace_repo: WorkspaceRepository
    attachment_repo: WorkspaceMaterialRepository
    get_material: GetMaterialUseCase

    async def __call__(
        self, tutor_id: UserId, workspace_id: WorkspaceId, material_id: MaterialId
    ) -> WorkspaceMaterialEntry:
        workspace = await self.workspace_repo.get_for_tutor(tutor_id, workspace_id)

        if not workspace.is_active:
            raise InvalidStateError("Workspace is archived")

        material = await self.get_material(tutor_id, material_id)

        if await self.attachment_repo.exists(workspace_id, material_id):
            raise ResourceAlreadyExistsError("WorkspaceMaterial", material_id)

        attachment = WorkspaceMaterial(workspace_id=workspace_id, material_id=material_id)
        await self.attachment_repo.create(attachment)
        await self.uow.commit()

        return WorkspaceMaterialEntry(
            material=MaterialSummary.of(material), attached_at=attachment.attached_at
        )


@dataclass(frozen=True, slots=True)
class DetachMaterialFromWorkspaceUseCase:
    uow: UnitOfWork
    workspace_repo: WorkspaceRepository
    attachment_repo: WorkspaceMaterialRepository

    async def __call__(
        self, tutor_id: UserId, workspace_id: WorkspaceId, material_id: MaterialId
    ) -> None:
        await self.workspace_repo.get_for_tutor(tutor_id, workspace_id)

        await self.attachment_repo.delete(workspace_id, material_id)
        await self.uow.commit()


@dataclass(frozen=True, slots=True)
class GetWorkspaceMaterialsUseCase:
    workspace_repo: WorkspaceRepository
    attachment_repo: WorkspaceMaterialRepository
    get_materials_by_ids: GetMaterialsByIdsUseCase

    async def __call__(
        self, tutor_id: UserId, workspace_id: WorkspaceId, page: PageRequest
    ) -> Page[WorkspaceMaterialEntry]:
        await self.workspace_repo.get_for_tutor(tutor_id, workspace_id)

        attachments = await self.attachment_repo.list_by_workspace(workspace_id, page)
        materials = await self.get_materials_by_ids(
            tutor_id, [attachment.material_id for attachment in attachments.items]
        )
        attached_at_by_id = {
            attachment.material_id: attachment.attached_at for attachment in attachments.items
        }

        return Page(
            items=[
                WorkspaceMaterialEntry(
                    material=MaterialSummary.of(material),
                    attached_at=attached_at_by_id[material.id],
                )
                for material in materials
            ],
            total=attachments.total,
        )
