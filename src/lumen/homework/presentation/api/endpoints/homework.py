from fastapi import APIRouter, status

from lumen.identity.presentation.api import CurrentTutorId
from lumen.shared.domain.ids import HomeworkId
from lumen.homework.application.dto import CreateHomeworkCommand, UpdateHomeworkCommand
from lumen.homework.presentation.api.dependencies import (
    CreateHomeworkUseCaseDep,
    DeleteHomeworkUseCaseDep,
    UpdateHomeworkUseCaseDep,
)
from lumen.homework.presentation.api.schemas.homework import (
    CreateHomeworkRequest,
    HomeworkResponse,
    UpdateHomeworkRequest,
)

router = APIRouter(prefix="/homeworks", tags=["homeworks"])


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
