from lumen.core.errors import ResourceNotFoundError
from lumen.core.schemas.pagination import PageRequest, PageResponse
from lumen.material.application.dto import MaterialSummary
from lumen.material.application.usecases import GetMaterialsByIdsUseCase
from lumen.shared.domain.ids import UserId, WorkspaceId
from lumen.workspace.application.dto import WorkspaceMaterialEntry
from lumen.workspace.domain.interfaces.repositories import (
    WorkspaceMaterialRepository,
    WorkspaceRepository,
)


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
