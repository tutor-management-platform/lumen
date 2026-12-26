from uuid import uuid4

import pytest

from lumen.core.errors import ResourceNotFoundError
from lumen.scheduling.application.attendance import (
    GetLessonAttendanceUseCase,
    ResetLessonAttendanceUseCase,
    SetLessonAttendanceCommand,
    SetLessonAttendanceUseCase,
)
from lumen.scheduling.domain.attendance import AttendanceStatus, LessonAttendance
from lumen.shared.domain.ids import TutorStudentId

ABSENT = SetLessonAttendanceCommand(status=AttendanceStatus.ABSENT, chargeable=True, notified=False)


class TestGetLessonAttendance:
    @pytest.fixture
    def use_case(self, lesson_repo, attendance_repo, get_members) -> GetLessonAttendanceUseCase:
        return GetLessonAttendanceUseCase(lesson_repo, attendance_repo, get_members)

    @pytest.fixture
    def lesson(self, make_lesson, workspace):
        return make_lesson(workspace_id=workspace.id)

    # GIVEN a lesson of a class with one member and no attendance marks
    # WHEN the tutor opens the attendance
    # THEN the members at the start of the lesson are listed, without a mark
    async def test_lists_the_members_at_the_start_of_the_lesson(
        self, use_case, get_members, tutor_id, workspace, lesson, member
    ):
        participants = await use_case(tutor_id, lesson.id)

        assert [participant.member for participant in participants] == [member]
        assert participants[0].attendance is None
        get_members.assert_awaited_once_with(tutor_id, workspace.id, lesson.scheduled_start)

    # GIVEN a class with two members, one of them marked absent
    # WHEN the tutor opens the attendance
    # THEN only this member has the absence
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

    # GIVEN a lesson outside a class
    # WHEN the tutor opens the attendance
    # THEN nobody is listed, and no members are looked up
    async def test_answers_no_one_for_a_lesson_outside_a_workspace(
        self, use_case, lesson_repo, get_members, make_lesson, tutor_id
    ):
        standalone = make_lesson()
        lesson_repo.get_for_tutor.return_value = standalone

        assert await use_case(tutor_id, standalone.id) == []
        get_members.assert_not_awaited()

    # GIVEN a lesson that the tutor does not have
    # WHEN the tutor opens the attendance
    # THEN the lesson is reported as not found, and nothing else is read
    async def test_stops_when_the_tutor_has_no_such_lesson(
        self, use_case, lesson_repo, attendance_repo, get_members, tutor_id, lesson
    ):
        lesson_repo.get_for_tutor.side_effect = ResourceNotFoundError("Lesson", lesson.id)

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, lesson.id)

        lesson_repo.get_for_tutor.assert_awaited_once_with(tutor_id, lesson.id)
        get_members.assert_not_awaited()
        attendance_repo.list_by_lesson.assert_not_awaited()


class TestSetLessonAttendance:
    @pytest.fixture
    def use_case(
        self, uow, lesson_repo, attendance_repo, get_members
    ) -> SetLessonAttendanceUseCase:
        return SetLessonAttendanceUseCase(uow, lesson_repo, attendance_repo, get_members)

    @pytest.fixture
    def lesson(self, make_lesson, workspace):
        return make_lesson(workspace_id=workspace.id)

    # GIVEN a student who was in the class at the start of the lesson
    # WHEN the tutor marks the student absent
    # THEN the absence is stored with its flags and returned with the member
    async def test_marks_the_member_absent(
        self, use_case, attendance_repo, get_members, uow, tutor_id, workspace, lesson, member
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
        get_members.assert_awaited_once_with(tutor_id, workspace.id, lesson.scheduled_start)
        assert participant.attendance == attendance
        uow.commit.assert_awaited_once()

    # GIVEN a student who is not in the class of the lesson
    # WHEN the tutor marks the student absent
    # THEN the student is reported as not found, and nothing is stored
    async def test_answers_not_found_for_a_student_outside_the_workspace(
        self, use_case, attendance_repo, uow, tutor_id, lesson
    ):
        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, lesson.id, TutorStudentId(uuid4()), ABSENT)

        attendance_repo.save.assert_not_awaited()
        uow.commit.assert_not_awaited()

    # GIVEN a lesson outside a class
    # WHEN the tutor marks a student absent
    # THEN the student is reported as not found, and nothing is stored
    async def test_answers_not_found_for_a_lesson_outside_a_workspace(
        self, use_case, lesson_repo, get_members, attendance_repo, make_lesson, tutor_id, member
    ):
        standalone = make_lesson()
        lesson_repo.get_for_tutor.return_value = standalone

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, standalone.id, member.membership.tutor_student_id, ABSENT)

        get_members.assert_not_awaited()
        attendance_repo.save.assert_not_awaited()

    # GIVEN a lesson that the tutor does not have
    # WHEN the tutor marks a student absent
    # THEN the lesson is reported as not found, and nothing is stored
    async def test_stops_when_the_tutor_has_no_such_lesson(
        self, use_case, lesson_repo, attendance_repo, get_members, uow, tutor_id, lesson, member
    ):
        lesson_repo.get_for_tutor.side_effect = ResourceNotFoundError("Lesson", lesson.id)

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, lesson.id, member.membership.tutor_student_id, ABSENT)

        lesson_repo.get_for_tutor.assert_awaited_once_with(tutor_id, lesson.id)
        get_members.assert_not_awaited()
        attendance_repo.save.assert_not_awaited()
        uow.commit.assert_not_awaited()


class TestResetLessonAttendance:
    @pytest.fixture
    def use_case(self, uow, lesson_repo, attendance_repo) -> ResetLessonAttendanceUseCase:
        return ResetLessonAttendanceUseCase(uow, lesson_repo, attendance_repo)

    # GIVEN a lesson of the tutor
    # WHEN the tutor resets the attendance of a student
    # THEN the mark is removed, and the change is saved
    async def test_drops_the_mark(self, use_case, attendance_repo, uow, tutor_id, lesson):
        tutor_student_id = TutorStudentId(uuid4())

        await use_case(tutor_id, lesson.id, tutor_student_id)

        attendance_repo.delete.assert_awaited_once_with(lesson.id, tutor_student_id)
        uow.commit.assert_awaited_once()

    # GIVEN a lesson that the tutor does not have
    # WHEN the tutor resets the attendance of a student
    # THEN the lesson is reported as not found, and nothing is removed
    async def test_stops_when_the_tutor_has_no_such_lesson(
        self, use_case, lesson_repo, attendance_repo, uow, tutor_id, lesson
    ):
        lesson_repo.get_for_tutor.side_effect = ResourceNotFoundError("Lesson", lesson.id)

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, lesson.id, TutorStudentId(uuid4()))

        lesson_repo.get_for_tutor.assert_awaited_once_with(tutor_id, lesson.id)
        attendance_repo.delete.assert_not_awaited()
        uow.commit.assert_not_awaited()
