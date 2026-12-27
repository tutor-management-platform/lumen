from typing import Annotated, assert_never

from fastapi import APIRouter, Query, Response, status

from lumen.core.deps import PageRequestDep
from lumen.core.schemas.pagination import PageResponse
from lumen.identity.domain.user import Role
from lumen.identity.presentation import CurrentClaims, CurrentTutorId
from lumen.shared.domain.ids import MaterialId, TutorStudentId, WorkspaceId
from lumen.workspace.domain.workspace import WorkspaceStatus
from lumen.workspace.presentation.dependencies.workspace import (
    ActivateWorkspaceUseCaseDep,
    AddStudentToWorkspaceUseCaseDep,
    ArchiveWorkspaceUseCaseDep,
    AttachMaterialToWorkspaceUseCaseDep,
    CreateWorkspaceUseCaseDep,
    DetachMaterialFromWorkspaceUseCaseDep,
    GetStudentWorkspaceUseCaseDep,
    GetWorkspaceMaterialDownloadUrlUseCaseDep,
    GetWorkspaceMaterialsUseCaseDep,
    GetWorkspaceMembersUseCaseDep,
    GetWorkspacesUseCaseDep,
    GetWorkspaceUseCaseDep,
    RemoveStudentFromWorkspaceUseCaseDep,
    UpdateWorkspaceUseCaseDep,
)
from lumen.workspace.presentation.schemas.workspace import (
    AddWorkspaceMemberRequest,
    AttachWorkspaceMaterialRequest,
    CreateWorkspaceRequest,
    StudentWorkspaceResponse,
    UpdateWorkspaceRequest,
    WorkspaceMaterialDownloadResponse,
    WorkspaceMaterialResponse,
    WorkspaceMemberResponse,
    WorkspaceResponse,
    WorkspaceSummaryResponse,
)

router = APIRouter(prefix="/workspaces", tags=["workspaces"])


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_workspace(
    request: CreateWorkspaceRequest,
    tutor_id: CurrentTutorId,
    use_case: CreateWorkspaceUseCaseDep,
) -> WorkspaceResponse:
    return WorkspaceResponse.of(await use_case(tutor_id, request.to_command()))


@router.get("")
async def get_workspaces(
    claims: CurrentClaims,
    page_request: PageRequestDep,
    use_case: GetWorkspacesUseCaseDep,
    status_filter: Annotated[WorkspaceStatus | None, Query(alias="status")] = None,
) -> PageResponse[WorkspaceSummaryResponse]:
    page = await use_case(claims, status_filter, page_request)
    return PageResponse.of(
        [WorkspaceSummaryResponse.model_validate(item) for item in page.items],
        page_request,
        page.total,
    )


@router.get("/{workspace_id}")
async def get_workspace(
    workspace_id: WorkspaceId,
    claims: CurrentClaims,
    get_tutor_workspace: GetWorkspaceUseCaseDep,
    get_student_workspace: GetStudentWorkspaceUseCaseDep,
) -> WorkspaceResponse | StudentWorkspaceResponse:
    match claims.role:
        case Role.TUTOR:
            return WorkspaceResponse.of(await get_tutor_workspace(claims.user_id, workspace_id))
        case Role.STUDENT:
            return StudentWorkspaceResponse.of(
                await get_student_workspace(claims.user_id, workspace_id)
            )
        case _:
            assert_never(claims.role)


@router.patch("/{workspace_id}")
async def update_workspace(
    workspace_id: WorkspaceId,
    request: UpdateWorkspaceRequest,
    tutor_id: CurrentTutorId,
    use_case: UpdateWorkspaceUseCaseDep,
) -> WorkspaceResponse:
    workspace = await use_case(tutor_id, workspace_id, request.to_command())
    return WorkspaceResponse.of(workspace)


@router.patch("/{workspace_id}/archive", status_code=status.HTTP_204_NO_CONTENT)
async def archive_workspace(
    workspace_id: WorkspaceId,
    tutor_id: CurrentTutorId,
    use_case: ArchiveWorkspaceUseCaseDep,
) -> Response:
    await use_case(tutor_id, workspace_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.patch("/{workspace_id}/activate", status_code=status.HTTP_204_NO_CONTENT)
async def activate_workspace(
    workspace_id: WorkspaceId,
    tutor_id: CurrentTutorId,
    use_case: ActivateWorkspaceUseCaseDep,
) -> Response:
    await use_case(tutor_id, workspace_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{workspace_id}/students", status_code=status.HTTP_201_CREATED)
async def add_member(
    workspace_id: WorkspaceId,
    request: AddWorkspaceMemberRequest,
    tutor_id: CurrentTutorId,
    use_case: AddStudentToWorkspaceUseCaseDep,
) -> WorkspaceMemberResponse:
    member = await use_case(tutor_id, workspace_id, request.tutor_student_id)
    return WorkspaceMemberResponse.of(member)


@router.get("/{workspace_id}/students")
async def get_members(
    workspace_id: WorkspaceId,
    tutor_id: CurrentTutorId,
    use_case: GetWorkspaceMembersUseCaseDep,
) -> list[WorkspaceMemberResponse]:
    members = await use_case(tutor_id, workspace_id)
    return [WorkspaceMemberResponse.of(member) for member in members]


@router.delete(
    "/{workspace_id}/students/{tutor_student_id}", status_code=status.HTTP_204_NO_CONTENT
)
async def remove_member(
    workspace_id: WorkspaceId,
    tutor_student_id: TutorStudentId,
    tutor_id: CurrentTutorId,
    use_case: RemoveStudentFromWorkspaceUseCaseDep,
) -> Response:
    await use_case(tutor_id, workspace_id, tutor_student_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{workspace_id}/materials", status_code=status.HTTP_201_CREATED)
async def attach_material(
    workspace_id: WorkspaceId,
    request: AttachWorkspaceMaterialRequest,
    tutor_id: CurrentTutorId,
    use_case: AttachMaterialToWorkspaceUseCaseDep,
) -> WorkspaceMaterialResponse:
    entry = await use_case(tutor_id, workspace_id, request.material_id)
    return WorkspaceMaterialResponse.of(entry)


@router.get("/{workspace_id}/materials")
async def get_workspace_materials(
    workspace_id: WorkspaceId,
    claims: CurrentClaims,
    page_request: PageRequestDep,
    use_case: GetWorkspaceMaterialsUseCaseDep,
) -> PageResponse[WorkspaceMaterialResponse]:
    page = await use_case(claims, workspace_id, page_request)
    return PageResponse.of(
        [WorkspaceMaterialResponse.of(entry) for entry in page.items],
        page_request,
        page.total,
    )


@router.get("/{workspace_id}/materials/{material_id}/download-url")
async def get_workspace_material_download_url(
    workspace_id: WorkspaceId,
    material_id: MaterialId,
    claims: CurrentClaims,
    use_case: GetWorkspaceMaterialDownloadUrlUseCaseDep,
) -> WorkspaceMaterialDownloadResponse:
    return WorkspaceMaterialDownloadResponse(url=await use_case(claims, workspace_id, material_id))


@router.delete("/{workspace_id}/materials/{material_id}", status_code=status.HTTP_204_NO_CONTENT)
async def detach_material(
    workspace_id: WorkspaceId,
    material_id: MaterialId,
    tutor_id: CurrentTutorId,
    use_case: DetachMaterialFromWorkspaceUseCaseDep,
) -> Response:
    await use_case(tutor_id, workspace_id, material_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
