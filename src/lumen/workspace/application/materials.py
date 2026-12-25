from pydantic import AwareDatetime, BaseModel

from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import InvalidStateError, ResourceAlreadyExistsError, ResourceNotFoundError
from lumen.core.schemas.pagination import PageResponse
from lumen.material.application.materials import (
    GetMaterialsByIdsUseCase,
    GetMaterialUseCase,
    MaterialSummary,
)
from lumen.shared.domain.ids import MaterialId, UserId, WorkspaceId
from lumen.shared.pagination import PageRequest
from lumen.workspace.domain.ports import WorkspaceMaterialRepository, WorkspaceRepository
from lumen.workspace.domain.workspace import WorkspaceMaterial


class WorkspaceMaterialEntry(BaseModel):
    material: MaterialSummary
    attached_at: AwareDatetime


class AttachMaterialToWorkspaceUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        workspace_repo: WorkspaceRepository,
        attachment_repo: WorkspaceMaterialRepository,
        get_material: GetMaterialUseCase,
    ) -> None:
        self.uow = uow
        self.workspace_repo = workspace_repo
        self.attachment_repo = attachment_repo
        self.get_material = get_material

    async def __call__(
        self, tutor_id: UserId, workspace_id: WorkspaceId, material_id: MaterialId
    ) -> WorkspaceMaterialEntry:
        workspace = await self.workspace_repo.get_by_id(workspace_id)
        if workspace is None or workspace.tutor_id != tutor_id:
            raise ResourceNotFoundError("Workspace", workspace_id)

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


class DetachMaterialFromWorkspaceUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        workspace_repo: WorkspaceRepository,
        attachment_repo: WorkspaceMaterialRepository,
    ) -> None:
        self.uow = uow
        self.workspace_repo = workspace_repo
        self.attachment_repo = attachment_repo

    async def __call__(
        self, tutor_id: UserId, workspace_id: WorkspaceId, material_id: MaterialId
    ) -> None:
        workspace = await self.workspace_repo.get_by_id(workspace_id)
        if workspace is None or workspace.tutor_id != tutor_id:
            raise ResourceNotFoundError("Workspace", workspace_id)

        await self.attachment_repo.delete(workspace_id, material_id)
        await self.uow.commit()


class GetWorkspaceMaterialsUseCase:
    def __init__(
        self,
        workspace_repo: WorkspaceRepository,
        attachment_repo: WorkspaceMaterialRepository,
        get_materials_by_ids: GetMaterialsByIdsUseCase,
    ) -> None:
        self.workspace_repo = workspace_repo
        self.attachment_repo = attachment_repo
        self.get_materials_by_ids = get_materials_by_ids

    async def __call__(
        self, tutor_id: UserId, workspace_id: WorkspaceId, page_request: PageRequest
    ) -> PageResponse[WorkspaceMaterialEntry]:
        workspace = await self.workspace_repo.get_by_id(workspace_id)
        if workspace is None or workspace.tutor_id != tutor_id:
            raise ResourceNotFoundError("Workspace", workspace_id)

        total = await self.attachment_repo.count_by_workspace(workspace_id)
        attachments = await self.attachment_repo.list_by_workspace(
            workspace_id, page_request.limit, page_request.offset
        )
        materials = await self.get_materials_by_ids(
            tutor_id, [attachment.material_id for attachment in attachments]
        )
        attached_at_by_id = {
            attachment.material_id: attachment.attached_at for attachment in attachments
        }

        return PageResponse.of(
            [
                WorkspaceMaterialEntry(
                    material=MaterialSummary.of(material),
                    attached_at=attached_at_by_id[material.id],
                )
                for material in materials
            ],
            page_request,
            total,
        )
