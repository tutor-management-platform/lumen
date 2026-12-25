import pytest

from lumen.core.errors import ResourceNotFoundError
from lumen.scheduling.application.attendance import GetLessonAttendanceUseCase
from lumen.scheduling.domain.attendance import LessonAttendance


@pytest.fixture
def use_case(lesson_repo, attendance_repo, get_members) -> GetLessonAttendanceUseCase:
    return GetLessonAttendanceUseCase(lesson_repo, attendance_repo, get_members)


@pytest.fixture
def lesson(make_lesson, workspace):
    return make_lesson(workspace_id=workspace.id)


class TestGetLessonAttendance:
    async def test_lists_every_member_of_the_workspace(
        self, use_case, get_members, tutor_id, workspace, lesson, member
    ):
        participants = await use_case(tutor_id, lesson.id)

        assert [participant.member for participant in participants] == [member]
        assert participants[0].attendance is None
        get_members.assert_awaited_once_with(tutor_id, workspace.id)

    async def test_attaches_the_absence_of_a_member(
        self, use_case, attendance_repo, get_members, tutor_id, lesson, member, make_member
    ):
        present = make_member("Ann Smith")
        get_members.return_value = [member, present]
        absence = LessonAttendance(
            lesson_id=lesson.id,
            tutor_student_id=member.membership.tutor_student_id,
            chargeable=True,
            notified=False,
        )
        attendance_repo.list_by_lesson.return_value = [absence]

        participants = await use_case(tutor_id, lesson.id)

        assert [participant.attendance for participant in participants] == [absence, None]
        attendance_repo.list_by_lesson.assert_awaited_once_with(lesson.id)

    async def test_answers_no_one_for_a_lesson_outside_a_workspace(
        self, use_case, lesson_repo, get_members, make_lesson, tutor_id
    ):
        standalone = make_lesson()
        lesson_repo.get_by_id.return_value = standalone

        assert await use_case(tutor_id, standalone.id) == []
        get_members.assert_not_awaited()

    async def test_answers_not_found_for_an_unknown_lesson(
        self, use_case, lesson_repo, tutor_id, lesson
    ):
        lesson_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, lesson.id)

    async def test_hides_another_tutors_lesson(self, use_case, get_members, other_tutor_id, lesson):
        with pytest.raises(ResourceNotFoundError):
            await use_case(other_tutor_id, lesson.id)

        get_members.assert_not_awaited()
