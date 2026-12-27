from datetime import timedelta
from typing import Annotated, assert_never

from fastapi import APIRouter, Query, Request, Response, status
from pydantic import AwareDatetime

from lumen.core.ratelimit.decorators import limit
from lumen.identity.domain.user import Role
from lumen.identity.presentation import CurrentClaims, CurrentTutorId
from lumen.scheduling.domain.lesson import LessonStatus
from lumen.scheduling.presentation.dependencies import (
    ChangeLessonStatusUseCaseDep,
    CreateLessonSeriesUseCaseDep,
    CreateLessonUseCaseDep,
    CreateMeetingUseCaseDep,
    DeleteFollowingLessonsUseCaseDep,
    DeleteLessonSeriesUseCaseDep,
    DeleteLessonUseCaseDep,
    GetLessonAttendanceUseCaseDep,
    GetLessonSeriesUseCaseDep,
    GetLessonsUseCaseDep,
    GetLessonUseCaseDep,
    GetStudentLessonsUseCaseDep,
    GetStudentLessonUseCaseDep,
    ListLessonSeriesUseCaseDep,
    MeetingPlatformDep,
    ResetLessonAttendanceUseCaseDep,
    SetLessonAttendanceUseCaseDep,
    UpdateFollowingLessonsUseCaseDep,
    UpdateLessonSeriesUseCaseDep,
    UpdateLessonUseCaseDep,
)
from lumen.scheduling.presentation.schemas import (
    ChangeLessonStatusRequest,
    CreateLessonRequest,
    CreateLessonSeriesRequest,
    LessonParticipantResponse,
    LessonResponse,
    LessonScope,
    LessonSeriesResponse,
    LessonSummaryResponse,
    MeetingResponse,
    SetLessonAttendanceRequest,
    StudentLessonResponse,
    StudentLessonSummaryResponse,
    UpcomingLessonsAction,
    UpdateLessonRequest,
    UpdateLessonSeriesRequest,
)
from lumen.shared.domain.ids import LessonId, LessonSeriesId, TutorStudentId, WorkspaceId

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
    claims: CurrentClaims,
    get_tutor_lessons: GetLessonsUseCaseDep,
    get_student_lessons: GetStudentLessonsUseCaseDep,
    start: Annotated[AwareDatetime, Query(alias="from")],
    end: Annotated[AwareDatetime, Query(alias="to")],
    status_filter: Annotated[LessonStatus | None, Query(alias="status")] = None,
    workspace_id: Annotated[WorkspaceId | None, Query(alias="workspaceId")] = None,
) -> list[LessonSummaryResponse] | list[StudentLessonSummaryResponse]:
    match claims.role:
        case Role.TUTOR:
            lessons = await get_tutor_lessons(
                claims.user_id, start, end, status_filter, workspace_id
            )
            return [LessonSummaryResponse.of(lesson) for lesson in lessons]
        case Role.STUDENT:
            entries = await get_student_lessons(
                claims.user_id, start, end, status_filter, workspace_id
            )
            return [StudentLessonSummaryResponse.of(entry) for entry in entries]
        case _:
            assert_never(claims.role)


@router.post("/series", status_code=status.HTTP_201_CREATED)
async def create_lesson_series(
    request: CreateLessonSeriesRequest,
    tutor_id: CurrentTutorId,
    use_case: CreateLessonSeriesUseCaseDep,
    skip_conflicts: Annotated[bool, Query(alias="skipConflicts")] = False,
) -> LessonSeriesResponse:
    return LessonSeriesResponse.of(await use_case(tutor_id, request.to_command(), skip_conflicts))


@router.get("/series")
async def list_lesson_series(
    tutor_id: CurrentTutorId,
    use_case: ListLessonSeriesUseCaseDep,
) -> list[LessonSeriesResponse]:
    return [LessonSeriesResponse.of(summary) for summary in await use_case(tutor_id)]


@router.get("/series/{series_id}")
async def get_lesson_series(
    series_id: LessonSeriesId,
    tutor_id: CurrentTutorId,
    use_case: GetLessonSeriesUseCaseDep,
) -> LessonSeriesResponse:
    return LessonSeriesResponse.of(await use_case(tutor_id, series_id))


@router.patch("/series/{series_id}")
async def update_lesson_series(
    series_id: LessonSeriesId,
    request: UpdateLessonSeriesRequest,
    tutor_id: CurrentTutorId,
    use_case: UpdateLessonSeriesUseCaseDep,
    skip_conflicts: Annotated[bool, Query(alias="skipConflicts")] = False,
) -> LessonSeriesResponse:
    summary = await use_case(tutor_id, series_id, request.to_command(), skip_conflicts)
    return LessonSeriesResponse.of(summary)


@router.delete("/series/{series_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_lesson_series(
    series_id: LessonSeriesId,
    lessons: UpcomingLessonsAction,
    tutor_id: CurrentTutorId,
    use_case: DeleteLessonSeriesUseCaseDep,
) -> Response:
    await use_case(tutor_id, series_id, keep_lessons=lessons is UpcomingLessonsAction.KEEP)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{lesson_id}")
async def get_lesson(
    lesson_id: LessonId,
    claims: CurrentClaims,
    get_tutor_lesson: GetLessonUseCaseDep,
    get_student_lesson: GetStudentLessonUseCaseDep,
) -> LessonResponse | StudentLessonResponse:
    match claims.role:
        case Role.TUTOR:
            return LessonResponse.of(await get_tutor_lesson(claims.user_id, lesson_id))
        case Role.STUDENT:
            return StudentLessonResponse.of(await get_student_lesson(claims.user_id, lesson_id))
        case _:
            assert_never(claims.role)


@router.patch("/{lesson_id}")
async def update_lesson(
    lesson_id: LessonId,
    request: UpdateLessonRequest,
    tutor_id: CurrentTutorId,
    update_one: UpdateLessonUseCaseDep,
    update_following: UpdateFollowingLessonsUseCaseDep,
    scope: LessonScope = LessonScope.THIS,
    skip_conflicts: Annotated[bool, Query(alias="skipConflicts")] = False,
) -> LessonResponse:
    command = request.to_command()
    if scope is LessonScope.FOLLOWING:
        lesson = await update_following(tutor_id, lesson_id, command, skip_conflicts)
    else:
        lesson = await update_one(tutor_id, lesson_id, command)
    return LessonResponse.of(lesson)


@router.delete("/{lesson_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_lesson(
    lesson_id: LessonId,
    tutor_id: CurrentTutorId,
    delete_one: DeleteLessonUseCaseDep,
    delete_following: DeleteFollowingLessonsUseCaseDep,
    scope: LessonScope = LessonScope.THIS,
) -> Response:
    if scope is LessonScope.FOLLOWING:
        await delete_following(tutor_id, lesson_id)
    else:
        await delete_one(tutor_id, lesson_id)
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
