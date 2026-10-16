from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Query, Request, Response, status
from pydantic import AwareDatetime

from lumen.core.ratelimit.decorators import limit
from lumen.identity.presentation.api import CurrentTutorId
from lumen.scheduling.domain.entities import LessonStatus
from lumen.scheduling.presentation.api.dependencies import (
    CreateLessonUseCaseDep,
    CreateMeetingUseCaseDep,
    DeleteLessonUseCaseDep,
    GetLessonsUseCaseDep,
    GetLessonUseCaseDep,
    UpdateLessonUseCaseDep,
)
from lumen.scheduling.presentation.api.schemas.lesson import (
    CreateLessonRequest,
    LessonResponse,
    LessonSummaryResponse,
    UpdateLessonRequest,
)
from lumen.scheduling.presentation.api.schemas.meeting import MeetingResponse
from lumen.shared.domain.ids import LessonId, WorkspaceId

router = APIRouter(prefix="/lessons", tags=["lessons"])


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_lesson(
    request: CreateLessonRequest,
    tutor_id: CurrentTutorId,
    use_case: CreateLessonUseCaseDep,
) -> LessonResponse:
    return LessonResponse.of(await use_case(tutor_id, request.to_command()))


@router.post("/meetings")
@limit(requests=20, window=timedelta(hours=1))
async def create_meeting(
    request: Request,
    tutor_id: CurrentTutorId,
    use_case: CreateMeetingUseCaseDep,
) -> MeetingResponse:
    meeting = await use_case(tutor_id)
    return MeetingResponse(meeting_url=meeting.url, google_meet_space=meeting.space_name)


@router.get("")
async def get_lessons(
    tutor_id: CurrentTutorId,
    use_case: GetLessonsUseCaseDep,
    start: Annotated[AwareDatetime, Query(alias="from")],
    end: Annotated[AwareDatetime, Query(alias="to")],
    status_filter: Annotated[LessonStatus | None, Query(alias="status")] = None,
    workspace_id: Annotated[WorkspaceId | None, Query(alias="workspaceId")] = None,
) -> list[LessonSummaryResponse]:
    lessons = await use_case(tutor_id, start, end, status_filter, workspace_id)
    return [LessonSummaryResponse.model_validate(lesson) for lesson in lessons]


@router.get("/{lesson_id}")
async def get_lesson(
    lesson_id: LessonId,
    tutor_id: CurrentTutorId,
    use_case: GetLessonUseCaseDep,
) -> LessonResponse:
    return LessonResponse.of(await use_case(tutor_id, lesson_id))


@router.patch("/{lesson_id}")
async def update_lesson(
    lesson_id: LessonId,
    request: UpdateLessonRequest,
    tutor_id: CurrentTutorId,
    use_case: UpdateLessonUseCaseDep,
) -> LessonResponse:
    return LessonResponse.of(await use_case(tutor_id, lesson_id, request.to_command()))


@router.delete("/{lesson_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_lesson(
    lesson_id: LessonId,
    tutor_id: CurrentTutorId,
    use_case: DeleteLessonUseCaseDep,
) -> Response:
    await use_case(tutor_id, lesson_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
