import pytest
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError

from lumen.identity.domain.entities import User
from lumen.identity.domain.enums import Role
from lumen.identity.infrastructure.db.repositories import SqlAlchemyUserRepository
from lumen.scheduling.domain.attendance import AttendanceStatus, LessonAttendance
from lumen.scheduling.infrastructure.repositories.attendance import (
    SqlAlchemyLessonAttendanceRepository,
)
from lumen.shared.domain.ids import TutorStudentId
from lumen.student.domain.student import TutorStudent
from lumen.student.infrastructure.repositories import SqlAlchemyTutorStudentRepository


@pytest.fixture
def attendances(session) -> SqlAlchemyLessonAttendanceRepository:
    return SqlAlchemyLessonAttendanceRepository(session)


@pytest.fixture
async def stored_roster_entries(session, tutor_id):
    users = SqlAlchemyUserRepository(session)
    roster = SqlAlchemyTutorStudentRepository(session)

    async def build(email: str) -> TutorStudentId:
        student = User(email=email, password_hash="hashed", full_name="John Doe", role=Role.STUDENT)
        await users.create(student)
        entry = TutorStudent(tutor_id=tutor_id, student_id=student.id)
        await roster.create(entry)
        return entry.id

    return build


@pytest.fixture
async def tutor_student_id(stored_roster_entries) -> TutorStudentId:
    return await stored_roster_entries("john@lumen.io")


@pytest.fixture
async def stored_lesson(lessons, lesson):
    await lessons.create(lesson)
    return lesson


@pytest.fixture
def make_absence(stored_lesson, tutor_student_id):
    def build(**overrides) -> LessonAttendance:
        defaults = {
            "lesson_id": stored_lesson.id,
            "tutor_student_id": tutor_student_id,
            "chargeable": False,
            "notified": True,
        }
        return LessonAttendance(**(defaults | overrides))

    return build


class TestSave:
    async def test_round_trips_an_absence(self, attendances, make_absence, stored_lesson):
        absence = make_absence()

        await attendances.save(absence)

        assert await attendances.list_by_lesson(stored_lesson.id) == [absence]

    async def test_overwrites_the_flags_of_an_existing_mark(
        self, attendances, make_absence, stored_lesson
    ):
        first = make_absence()
        await attendances.save(first)

        await attendances.save(make_absence(chargeable=True, notified=False))

        [stored] = await attendances.list_by_lesson(stored_lesson.id)
        assert stored.chargeable is True
        assert stored.notified is False
        assert stored.created_at == first.created_at

    async def test_rejects_a_stored_attended_mark(self, attendances, make_absence):
        with pytest.raises(IntegrityError):
            await attendances.save(make_absence(status=AttendanceStatus.ATTENDED))


class TestDelete:
    async def test_removes_the_mark(
        self, attendances, make_absence, stored_lesson, tutor_student_id
    ):
        await attendances.save(make_absence())

        await attendances.delete(stored_lesson.id, tutor_student_id)

        assert await attendances.list_by_lesson(stored_lesson.id) == []

    async def test_keeps_the_marks_of_other_students(
        self, attendances, make_absence, stored_lesson, tutor_student_id, stored_roster_entries
    ):
        other = make_absence(tutor_student_id=await stored_roster_entries("ann@lumen.io"))
        await attendances.save(make_absence())
        await attendances.save(other)

        await attendances.delete(stored_lesson.id, tutor_student_id)

        assert await attendances.list_by_lesson(stored_lesson.id) == [other]

    async def test_stays_quiet_without_a_mark(self, attendances, stored_lesson, tutor_student_id):
        await attendances.delete(stored_lesson.id, tutor_student_id)


class TestListByLesson:
    async def test_keeps_only_the_given_lesson(
        self, attendances, lessons, make_lesson, make_absence, stored_lesson
    ):
        other_lesson = make_lesson(scheduled_start=stored_lesson.scheduled_end)
        await lessons.create(other_lesson)
        absence = make_absence()
        await attendances.save(absence)
        await attendances.save(make_absence(lesson_id=other_lesson.id))

        assert await attendances.list_by_lesson(stored_lesson.id) == [absence]


class TestCascade:
    async def test_drops_the_marks_with_the_lesson(
        self, attendances, lessons, make_absence, stored_lesson
    ):
        await attendances.save(make_absence())

        await lessons.delete(stored_lesson.id)

        assert await attendances.list_by_lesson(stored_lesson.id) == []

    async def test_drops_the_marks_with_the_roster_entry(
        self, attendances, session, make_absence, stored_lesson, tutor_student_id
    ):
        await attendances.save(make_absence())

        await session.execute(
            sa.text("DELETE FROM tutor_student WHERE id = :id"), {"id": tutor_student_id}
        )

        assert await attendances.list_by_lesson(stored_lesson.id) == []


class TestListUnchargedByTutor:
    async def test_lists_only_the_absences_without_charge(
        self, attendances, make_absence, stored_roster_entries, tutor_id
    ):
        excused = make_absence()
        await attendances.save(excused)
        await attendances.save(
            make_absence(
                tutor_student_id=await stored_roster_entries("mia@lumen.io"), chargeable=True
            )
        )

        assert await attendances.list_uncharged_by_tutor(tutor_id) == [excused]

    async def test_skips_the_lessons_of_another_tutor(
        self, attendances, make_absence, other_tutor_id
    ):
        await attendances.save(make_absence())

        assert await attendances.list_uncharged_by_tutor(other_tutor_id) == []
