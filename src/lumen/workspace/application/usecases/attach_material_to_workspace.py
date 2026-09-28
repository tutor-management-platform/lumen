from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import (
    InvalidStateError,
    ResourceAlreadyExistsError,
    ResourceNotFoundError,
)
from lumen.material.application.dto import MaterialSummary
from lumen.material.application.usecases import GetMaterialUseCase
from lumen.shared.domain.ids import MaterialId, UserId, WorkspaceId
from lumen.workspace.application.dto import WorkspaceMaterialEntry
from lumen.workspace.domain.entities import WorkspaceMaterial
from lumen.workspace.domain.interfaces.repositories import (
    WorkspaceMaterialRepository,
    WorkspaceRepository,
)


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
