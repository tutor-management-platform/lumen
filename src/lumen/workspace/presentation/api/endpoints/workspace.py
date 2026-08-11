from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from lumen.core.deps import PageRequestDep
from lumen.core.schemas.pagination import PageResponse
from lumen.identity.presentation.api import CurrentTutorId
from lumen.shared.domain.ids import TutorStudentId, WorkspaceId
from lumen.workspace.domain.enums import WorkspaceStatus
from lumen.workspace.presentation.api.dependencies import (
    ActivateWorkspaceUseCaseDep,
    AddStudentToWorkspaceUseCaseDep,
    ArchiveWorkspaceUseCaseDep,
    CreateWorkspaceUseCaseDep,
    GetWorkspacesUseCaseDep,
    GetWorkspaceUseCaseDep,
    RemoveStudentFromWorkspaceUseCaseDep,
    UpdateWorkspaceUseCaseDep,
    WorkspaceMembersUseCaseDep,
)
from lumen.workspace.presentation.api.schemas.workspace import (
    AddWorkspaceMemberRequest,
    CreateWorkspaceRequest,
    UpdateWorkspaceRequest,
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
    tutor_id: CurrentTutorId,
    page_request: PageRequestDep,
    use_case: GetWorkspacesUseCaseDep,
    status_filter: Annotated[WorkspaceStatus | None, Query(alias="status")] = None,
) -> PageResponse[WorkspaceSummaryResponse]:
    page = await use_case(tutor_id, status_filter, page_request)
    return PageResponse.of(
        [WorkspaceSummaryResponse.model_validate(item) for item in page.content],
        page_request,
        page.total_elements,
    )


@router.get("/{workspace_id}")
async def get_workspace(
    workspace_id: WorkspaceId,
    tutor_id: CurrentTutorId,
    use_case: GetWorkspaceUseCaseDep,
) -> WorkspaceResponse:
    return WorkspaceResponse.of(await use_case(tutor_id, workspace_id))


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
    use_case: WorkspaceMembersUseCaseDep,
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
