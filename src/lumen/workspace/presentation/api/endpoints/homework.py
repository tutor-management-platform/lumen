from typing import Annotated

from fastapi import APIRouter, Query, status

from lumen.core.deps import PageRequestDep
from lumen.core.schemas.pagination import PageResponse
from lumen.identity.presentation.api.dependencies import CurrentClaims, CurrentTutorId
from lumen.shared.domain.ids import HomeworkId, WorkspaceId
from lumen.workspace.application.dto.homework import CreateHomeworkCommand, UpdateHomeworkCommand
from lumen.workspace.domain.enums.homework_status import HomeworkStatus
from lumen.workspace.presentation.api.dependencies import (
    CreateHomeworkUseCaseDep,
    DeleteHomeworkUseCaseDep,
    GetHomeworksUseCaseDep,
    UpdateHomeworkUseCaseDep,
)
from lumen.workspace.presentation.api.schemas.homework import (
    CreateHomeworkRequest,
    HomeworkResponse,
    UpdateHomeworkRequest,
)

router = APIRouter(prefix="/homeworks", tags=["homeworks"])


@router.get("", response_model=PageResponse[HomeworkResponse])
async def get_homeworks(
    claims: CurrentClaims,
    page_request: PageRequestDep,
    use_case: GetHomeworksUseCaseDep,
    workspace_id: Annotated[WorkspaceId | None, Query(alias="workspaceId")] = None,
    status_filter: Annotated[HomeworkStatus | None, Query(alias="status")] = None,
) -> PageResponse[HomeworkResponse]:
    homeworks_page = await use_case(claims, workspace_id, status_filter, page_request)
    return PageResponse.of(
        content=[HomeworkResponse.of(h) for h in homeworks_page.content],
        page_request=page_request,
        total_elements=homeworks_page.total_elements,
    )


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_homework(
    request: CreateHomeworkRequest,
    tutor_id: CurrentTutorId,
    use_case: CreateHomeworkUseCaseDep,
) -> HomeworkResponse:
    command = CreateHomeworkCommand(**request.model_dump())
    homework = await use_case(tutor_id, command)
    return HomeworkResponse.of(homework)


@router.patch("/{homework_id}", status_code=status.HTTP_204_NO_CONTENT)
async def update_homework(
    homework_id: HomeworkId,
    request: UpdateHomeworkRequest,
    tutor_id: CurrentTutorId,
    use_case: UpdateHomeworkUseCaseDep,
) -> None:
    command = UpdateHomeworkCommand(**request.model_dump(exclude_unset=True))
    await use_case(tutor_id, homework_id, command)


@router.delete("/{homework_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_homework(
    homework_id: HomeworkId,
    tutor_id: CurrentTutorId,
    use_case: DeleteHomeworkUseCaseDep,
) -> None:
    await use_case(tutor_id, homework_id)
