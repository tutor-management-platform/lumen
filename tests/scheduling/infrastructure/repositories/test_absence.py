from datetime import timedelta

import pytest
import sqlalchemy as sa

from lumen.identity.domain.user import Role, User
from lumen.identity.infrastructure.repositories import SqlAlchemyUserRepository
from lumen.scheduling.domain.absence import LessonAbsence
from lumen.scheduling.infrastructure.repositories.absence import SqlAlchemyLessonAbsenceRepository
from lumen.shared.domain.ids import TutorStudentId
from lumen.student.domain.student import TutorStudent
from lumen.student.infrastructure.repositories import SqlAlchemyTutorStudentRepository


@pytest.fixture
def absences(session) -> SqlAlchemyLessonAbsenceRepository:
    return SqlAlchemyLessonAbsenceRepository(session)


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
    def build(**overrides) -> LessonAbsence:
        defaults = {
            "lesson_id": stored_lesson.id,
            "tutor_student_id": tutor_student_id,
            "chargeable": False,
            "notified": True,
        }
        return LessonAbsence(**(defaults | overrides))

    return build


class TestSave:
    # GIVEN a lesson and a student of the tutor
    # WHEN an absence is stored and read back
    # THEN the stored absence is the same
    async def test_round_trips_an_absence(self, absences, make_absence, stored_lesson):
        absence = make_absence()

        await absences.save(absence)

        assert await absences.list_by_lesson(stored_lesson.id) == [absence]

    # GIVEN a stored absence that is free of charge
    # WHEN the same student is marked again with other flags
    # THEN there is one mark with the new flags and the old creation time
    async def test_overwrites_the_flags_of_an_existing_mark(
        self, absences, make_absence, stored_lesson
    ):
        first = make_absence()
        await absences.save(first)

        await absences.save(make_absence(chargeable=True, notified=False))

        [stored] = await absences.list_by_lesson(stored_lesson.id)
        assert stored.chargeable is True
        assert stored.notified is False
        assert stored.created_at == first.created_at


class TestDelete:
    # GIVEN a stored absence
    # WHEN it is deleted
    # THEN the lesson has no marks
    async def test_removes_the_mark(self, absences, make_absence, stored_lesson, tutor_student_id):
        await absences.save(make_absence())

        await absences.delete(stored_lesson.id, tutor_student_id)

        assert await absences.list_by_lesson(stored_lesson.id) == []

    # GIVEN a lesson with the absences of two students
    # WHEN the absence of one of them is deleted
    # THEN the absence of the other stays
    async def test_keeps_the_marks_of_other_students(
        self, absences, make_absence, stored_lesson, tutor_student_id, stored_roster_entries
    ):
        other = make_absence(tutor_student_id=await stored_roster_entries("ann@lumen.io"))
        await absences.save(make_absence())
        await absences.save(other)

        await absences.delete(stored_lesson.id, tutor_student_id)

        assert await absences.list_by_lesson(stored_lesson.id) == [other]

    # GIVEN a lesson without marks
    # WHEN the mark of a student is deleted
    # THEN nothing happens and no error is raised
    async def test_stays_quiet_without_a_mark(self, absences, stored_lesson, tutor_student_id):
        await absences.delete(stored_lesson.id, tutor_student_id)


class TestListByLesson:
    # GIVEN two lessons with an absence in each
    # WHEN the marks of one lesson are listed
    # THEN only its own mark is returned
    async def test_keeps_only_the_given_lesson(
        self, absences, lessons, make_lesson, make_absence, stored_lesson
    ):
        other_lesson = make_lesson(scheduled_start=stored_lesson.scheduled_end)
        await lessons.create(other_lesson)
        absence = make_absence()
        await absences.save(absence)
        await absences.save(make_absence(lesson_id=other_lesson.id))

        assert await absences.list_by_lesson(stored_lesson.id) == [absence]


class TestCascade:
    # GIVEN a lesson with a stored absence
    # WHEN the lesson is deleted
    # THEN the mark is removed too
    async def test_drops_the_marks_with_the_lesson(
        self, absences, lessons, make_absence, stored_lesson
    ):
        await absences.save(make_absence())

        await lessons.delete(stored_lesson.id)

        assert await absences.list_by_lesson(stored_lesson.id) == []

    # GIVEN a student with a stored absence
    # WHEN the roster entry of the student is deleted in the database
    # THEN the mark is removed too
    async def test_drops_the_marks_with_the_roster_entry(
        self, absences, session, make_absence, stored_lesson, tutor_student_id
    ):
        await absences.save(make_absence())

        await session.execute(
            sa.text("DELETE FROM tutor_student WHERE id = :id"), {"id": tutor_student_id}
        )

        assert await absences.list_by_lesson(stored_lesson.id) == []


class TestListUnchargedForTutor:
    # GIVEN an absence that is free of charge and one that is charged
    # WHEN the absences without a charge are listed
    # THEN only the free one is returned
    async def test_lists_only_the_absences_without_charge(
        self, absences, make_absence, stored_roster_entries, tutor_id
    ):
        excused = make_absence()
        await absences.save(excused)
        await absences.save(
            make_absence(
                tutor_student_id=await stored_roster_entries("mia@lumen.io"), chargeable=True
            )
        )

        assert await absences.list_uncharged_for_tutor(tutor_id) == [excused]

    # GIVEN an absence in a lesson of the tutor
    # WHEN the absences of another tutor are listed
    # THEN the list is empty
    async def test_skips_the_lessons_of_another_tutor(self, absences, make_absence, other_tutor_id):
        await absences.save(make_absence())

        assert await absences.list_uncharged_for_tutor(other_tutor_id) == []


class TestListForStudents:
    # GIVEN absences of two students in two lessons
    # WHEN the absences of one student in those lessons are listed
    # THEN only the absences of that student are returned
    async def test_lists_only_the_absences_of_the_students(
        self, absences, lessons, make_lesson, make_absence, stored_lesson, stored_roster_entries
    ):
        other_lesson = make_lesson(
            scheduled_start=stored_lesson.scheduled_start + timedelta(days=1)
        )
        await lessons.create(other_lesson)
        other_student = await stored_roster_entries("jane@lumen.io")
        own = make_absence()
        own_later = make_absence(lesson_id=other_lesson.id, chargeable=True)
        for absence in (own, own_later, make_absence(tutor_student_id=other_student)):
            await absences.save(absence)

        listed = await absences.list_for_students(
            [stored_lesson.id, other_lesson.id], [own.tutor_student_id]
        )

        assert sorted((absence.lesson_id, absence.chargeable) for absence in listed) == sorted(
            [(own.lesson_id, False), (own_later.lesson_id, True)]
        )
