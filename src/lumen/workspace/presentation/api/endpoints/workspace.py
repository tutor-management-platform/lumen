from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status

from lumen.core.deps import PageRequestDep
from lumen.core.schemas.pagination import PageResponse
from lumen.identity.presentation.api import CurrentTutorId
from lumen.shared.domain.ids import StudentId, WorkspaceId
from lumen.workspace.application.usecases import (
    ActivateWorkspaceUseCase,
    AddStudentToWorkspaceUseCase,
    ArchiveWorkspaceUseCase,
    CreateWorkspaceUseCase,
    GetWorkspaceMembersUseCase,
    GetWorkspacesUseCase,
    GetWorkspaceUseCase,
    RemoveStudentFromWorkspaceUseCase,
    UpdateWorkspaceUseCase,
)
from lumen.workspace.domain.enums import WorkspaceStatus
from lumen.workspace.presentation.api.dependencies import (
    get_activate_workspace_use_case,
    get_add_student_use_case,
    get_archive_workspace_use_case,
    get_create_workspace_use_case,
    get_remove_student_use_case,
    get_update_workspace_use_case,
    get_workspace_members_use_case,
    get_workspace_use_case,
    get_workspaces_use_case,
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
    use_case: Annotated[CreateWorkspaceUseCase, Depends(get_create_workspace_use_case)],
) -> WorkspaceResponse:
    return WorkspaceResponse.of(await use_case.execute(tutor_id, request.to_command()))


@router.get("")
async def get_workspaces(
    tutor_id: CurrentTutorId,
    page_request: PageRequestDep,
    use_case: Annotated[GetWorkspacesUseCase, Depends(get_workspaces_use_case)],
    status_filter: Annotated[WorkspaceStatus | None, Query(alias="status")] = None,
) -> PageResponse[WorkspaceSummaryResponse]:
    page = await use_case.execute(tutor_id, status_filter, page_request)
    return PageResponse.of(
        [WorkspaceSummaryResponse.model_validate(item) for item in page.content],
        page_request,
        page.total_elements,
    )


@router.get("/{workspace_id}")
async def get_workspace(
    workspace_id: WorkspaceId,
    tutor_id: CurrentTutorId,
    use_case: Annotated[GetWorkspaceUseCase, Depends(get_workspace_use_case)],
) -> WorkspaceResponse:
    return WorkspaceResponse.of(await use_case.execute(tutor_id, workspace_id))


@router.patch("/{workspace_id}")
async def update_workspace(
    workspace_id: WorkspaceId,
    request: UpdateWorkspaceRequest,
    tutor_id: CurrentTutorId,
    use_case: Annotated[UpdateWorkspaceUseCase, Depends(get_update_workspace_use_case)],
) -> WorkspaceResponse:
    workspace = await use_case.execute(tutor_id, workspace_id, request.to_command())
    return WorkspaceResponse.of(workspace)


@router.patch("/{workspace_id}/archive", status_code=status.HTTP_204_NO_CONTENT)
async def archive_workspace(
    workspace_id: WorkspaceId,
    tutor_id: CurrentTutorId,
    use_case: Annotated[ArchiveWorkspaceUseCase, Depends(get_archive_workspace_use_case)],
) -> Response:
    await use_case.execute(tutor_id, workspace_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.patch("/{workspace_id}/activate", status_code=status.HTTP_204_NO_CONTENT)
async def activate_workspace(
    workspace_id: WorkspaceId,
    tutor_id: CurrentTutorId,
    use_case: Annotated[ActivateWorkspaceUseCase, Depends(get_activate_workspace_use_case)],
) -> Response:
    await use_case.execute(tutor_id, workspace_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{workspace_id}/students", status_code=status.HTTP_201_CREATED)
async def add_member(
    workspace_id: WorkspaceId,
    request: AddWorkspaceMemberRequest,
    tutor_id: CurrentTutorId,
    use_case: Annotated[AddStudentToWorkspaceUseCase, Depends(get_add_student_use_case)],
) -> WorkspaceMemberResponse:
    member = await use_case.execute(tutor_id, workspace_id, StudentId(request.student_id))
    return WorkspaceMemberResponse.of(member)


@router.get("/{workspace_id}/students")
async def get_members(
    workspace_id: WorkspaceId,
    tutor_id: CurrentTutorId,
    use_case: Annotated[GetWorkspaceMembersUseCase, Depends(get_workspace_members_use_case)],
) -> list[WorkspaceMemberResponse]:
    members = await use_case.execute(tutor_id, workspace_id)
    return [WorkspaceMemberResponse.of(member) for member in members]


@router.delete("/{workspace_id}/students/{student_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_member(
    workspace_id: WorkspaceId,
    student_id: StudentId,
    tutor_id: CurrentTutorId,
    use_case: Annotated[RemoveStudentFromWorkspaceUseCase, Depends(get_remove_student_use_case)],
) -> Response:
    await use_case.execute(tutor_id, workspace_id, student_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
