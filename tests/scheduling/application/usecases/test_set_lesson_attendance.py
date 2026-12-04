from uuid import uuid4

import pytest

from lumen.core.errors import ResourceNotFoundError
from lumen.scheduling.application.dto import SetLessonAttendanceCommand
from lumen.scheduling.application.usecases import SetLessonAttendanceUseCase
from lumen.scheduling.domain.entities import AttendanceStatus
from lumen.shared.domain.ids import TutorStudentId

ABSENT = SetLessonAttendanceCommand(status=AttendanceStatus.ABSENT, chargeable=True, notified=False)


@pytest.fixture
def use_case(uow, lesson_repo, attendance_repo, get_members) -> SetLessonAttendanceUseCase:
    return SetLessonAttendanceUseCase(uow, lesson_repo, attendance_repo, get_members)


@pytest.fixture
def lesson(make_lesson, workspace):
    return make_lesson(workspace_id=workspace.id)


class TestSetLessonAttendance:
    async def test_marks_the_member_absent(
        self, use_case, attendance_repo, uow, tutor_id, lesson, member
    ):
        tutor_student_id = member.membership.tutor_student_id

        participant = await use_case(tutor_id, lesson.id, tutor_student_id, ABSENT)

        attendance = attendance_repo.save.await_args.args[0]
        assert attendance.lesson_id == lesson.id
        assert attendance.tutor_student_id == tutor_student_id
        assert attendance.status is AttendanceStatus.ABSENT
        assert attendance.chargeable is True
        assert attendance.notified is False
        assert participant.member == member
        assert participant.attendance == attendance
        uow.commit.assert_awaited_once()

    async def test_answers_not_found_for_a_student_outside_the_workspace(
        self, use_case, attendance_repo, uow, tutor_id, lesson
    ):
        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, lesson.id, TutorStudentId(uuid4()), ABSENT)

        attendance_repo.save.assert_not_awaited()
        uow.commit.assert_not_awaited()

    async def test_answers_not_found_for_a_lesson_outside_a_workspace(
        self, use_case, lesson_repo, get_members, attendance_repo, make_lesson, tutor_id, member
    ):
        standalone = make_lesson()
        lesson_repo.get_by_id.return_value = standalone

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, standalone.id, member.membership.tutor_student_id, ABSENT)

        get_members.assert_not_awaited()
        attendance_repo.save.assert_not_awaited()

    async def test_hides_another_tutors_lesson(
        self, use_case, attendance_repo, other_tutor_id, lesson, member
    ):
        with pytest.raises(ResourceNotFoundError):
            await use_case(other_tutor_id, lesson.id, member.membership.tutor_student_id, ABSENT)

        attendance_repo.save.assert_not_awaited()
