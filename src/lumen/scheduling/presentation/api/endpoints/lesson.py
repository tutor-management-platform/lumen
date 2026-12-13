from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Query, Request, Response, status
from pydantic import AwareDatetime

from lumen.core.ratelimit.decorators import limit
from lumen.identity.presentation.api import CurrentTutorId
from lumen.scheduling.domain.entities import LessonStatus
from lumen.scheduling.presentation.api.dependencies import (
    ChangeLessonStatusUseCaseDep,
    CreateLessonUseCaseDep,
    CreateMeetingUseCaseDep,
    DeleteLessonUseCaseDep,
    GetLessonAttendanceUseCaseDep,
    GetLessonsUseCaseDep,
    GetLessonUseCaseDep,
    MeetingPlatformDep,
    ResetLessonAttendanceUseCaseDep,
    SetLessonAttendanceUseCaseDep,
    UpdateLessonUseCaseDep,
)
from lumen.scheduling.presentation.api.schemas.lesson import (
    ChangeLessonStatusRequest,
    CreateLessonRequest,
    LessonParticipantResponse,
    LessonResponse,
    LessonSummaryResponse,
    SetLessonAttendanceRequest,
    UpdateLessonRequest,
)
from lumen.scheduling.presentation.api.schemas.meeting import MeetingResponse
from lumen.shared.domain.ids import LessonId, TutorStudentId, WorkspaceId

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
    platform: MeetingPlatformDep,
    tutor_id: CurrentTutorId,
    use_case: CreateMeetingUseCaseDep,
) -> MeetingResponse:
    meeting = await use_case(tutor_id)
    return MeetingResponse(
        meeting_url=meeting.url, meeting_platform=platform, meeting_id=meeting.meeting_id
    )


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
    return [LessonSummaryResponse.of(lesson) for lesson in lessons]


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


@router.patch("/{lesson_id}/status")
async def change_lesson_status(
    lesson_id: LessonId,
    request: ChangeLessonStatusRequest,
    tutor_id: CurrentTutorId,
    use_case: ChangeLessonStatusUseCaseDep,
) -> LessonResponse:
    return LessonResponse.of(await use_case(tutor_id, lesson_id, request.to_command()))


@router.get("/{lesson_id}/attendance")
async def get_lesson_attendance(
    lesson_id: LessonId,
    tutor_id: CurrentTutorId,
    use_case: GetLessonAttendanceUseCaseDep,
) -> list[LessonParticipantResponse]:
    participants = await use_case(tutor_id, lesson_id)
    return [LessonParticipantResponse.of(participant) for participant in participants]


@router.put("/{lesson_id}/attendance/{tutor_student_id}")
async def set_lesson_attendance(
    lesson_id: LessonId,
    tutor_student_id: TutorStudentId,
    request: SetLessonAttendanceRequest,
    tutor_id: CurrentTutorId,
    use_case: SetLessonAttendanceUseCaseDep,
) -> LessonParticipantResponse:
    participant = await use_case(tutor_id, lesson_id, tutor_student_id, request.to_command())
    return LessonParticipantResponse.of(participant)


@router.delete("/{lesson_id}/attendance/{tutor_student_id}", status_code=status.HTTP_204_NO_CONTENT)
async def reset_lesson_attendance(
    lesson_id: LessonId,
    tutor_student_id: TutorStudentId,
    tutor_id: CurrentTutorId,
    use_case: ResetLessonAttendanceUseCaseDep,
) -> Response:
    await use_case(tutor_id, lesson_id, tutor_student_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
