import pytest
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError

from lumen.identity.domain.user import Role, User
from lumen.identity.infrastructure.repositories import SqlAlchemyUserRepository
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
    # GIVEN a lesson and a student of the tutor
    # WHEN an absence is stored and read back
    # THEN the stored absence is the same
    async def test_round_trips_an_absence(self, attendances, make_absence, stored_lesson):
        absence = make_absence()

        await attendances.save(absence)

        assert await attendances.list_by_lesson(stored_lesson.id) == [absence]

    # GIVEN a stored absence that is free of charge
    # WHEN the same student is marked again with other flags
    # THEN there is one mark with the new flags and the old creation time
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

    # GIVEN a mark with the status "attended"
    # WHEN it is stored
    # THEN the database refuses it, because only absences are kept
    async def test_rejects_a_stored_attended_mark(self, attendances, make_absence):
        with pytest.raises(IntegrityError):
            await attendances.save(make_absence(status=AttendanceStatus.ATTENDED))


class TestDelete:
    # GIVEN a stored absence
    # WHEN it is deleted
    # THEN the lesson has no marks
    async def test_removes_the_mark(
        self, attendances, make_absence, stored_lesson, tutor_student_id
    ):
        await attendances.save(make_absence())

        await attendances.delete(stored_lesson.id, tutor_student_id)

        assert await attendances.list_by_lesson(stored_lesson.id) == []

    # GIVEN a lesson with the absences of two students
    # WHEN the absence of one of them is deleted
    # THEN the absence of the other stays
    async def test_keeps_the_marks_of_other_students(
        self, attendances, make_absence, stored_lesson, tutor_student_id, stored_roster_entries
    ):
        other = make_absence(tutor_student_id=await stored_roster_entries("ann@lumen.io"))
        await attendances.save(make_absence())
        await attendances.save(other)

        await attendances.delete(stored_lesson.id, tutor_student_id)

        assert await attendances.list_by_lesson(stored_lesson.id) == [other]

    # GIVEN a lesson without marks
    # WHEN the mark of a student is deleted
    # THEN nothing happens and no error is raised
    async def test_stays_quiet_without_a_mark(self, attendances, stored_lesson, tutor_student_id):
        await attendances.delete(stored_lesson.id, tutor_student_id)


class TestListByLesson:
    # GIVEN two lessons with an absence in each
    # WHEN the marks of one lesson are listed
    # THEN only its own mark is returned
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
    # GIVEN a lesson with a stored absence
    # WHEN the lesson is deleted
    # THEN the mark is removed too
    async def test_drops_the_marks_with_the_lesson(
        self, attendances, lessons, make_absence, stored_lesson
    ):
        await attendances.save(make_absence())

        await lessons.delete(stored_lesson.id)

        assert await attendances.list_by_lesson(stored_lesson.id) == []

    # GIVEN a student with a stored absence
    # WHEN the roster entry of the student is deleted in the database
    # THEN the mark is removed too
    async def test_drops_the_marks_with_the_roster_entry(
        self, attendances, session, make_absence, stored_lesson, tutor_student_id
    ):
        await attendances.save(make_absence())

        await session.execute(
            sa.text("DELETE FROM tutor_student WHERE id = :id"), {"id": tutor_student_id}
        )

        assert await attendances.list_by_lesson(stored_lesson.id) == []


class TestListUnchargedForTutor:
    # GIVEN an absence that is free of charge and one that is charged
    # WHEN the absences without a charge are listed
    # THEN only the free one is returned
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

        assert await attendances.list_uncharged_for_tutor(tutor_id) == [excused]

    # GIVEN an absence in a lesson of the tutor
    # WHEN the absences of another tutor are listed
    # THEN the list is empty
    async def test_skips_the_lessons_of_another_tutor(
        self, attendances, make_absence, other_tutor_id
    ):
        await attendances.save(make_absence())

        assert await attendances.list_uncharged_for_tutor(other_tutor_id) == []
