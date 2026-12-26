from datetime import UTC, datetime

import sqlalchemy as sa

from lumen.identity.domain.user import Role, User
from lumen.identity.infrastructure.repositories import SqlAlchemyUserRepository
from lumen.student.domain.student import TutorStudent
from lumen.student.infrastructure.repositories import SqlAlchemyTutorStudentRepository

PREVIOUS_REVISION = "a8f3c61d2b97"
MARKED_AT = datetime(2026, 11, 7, 12, 0, tzinfo=UTC)


async def create_roster_entry(session) -> TutorStudent:
    users = SqlAlchemyUserRepository(session)
    tutor, student = (
        User(email=f"{role}@lumen.io", password_hash="hashed", full_name="Ada", role=role)
        for role in (Role.TUTOR, Role.STUDENT)
    )
    await users.create(tutor)
    await users.create(student)
    entry = TutorStudent(tutor_id=tutor.id, student_id=student.id)
    await SqlAlchemyTutorStudentRepository(session).create(entry)
    await session.commit()
    return entry


# GIVEN a student marked absent before the migration
# WHEN the migration runs, is taken back and runs again
# THEN the absence is kept every time with its flags, and has a status only in the old table
async def test_keeps_the_stored_absences(session, alembic):
    entry = await create_roster_entry(session)
    alembic("downgrade", PREVIOUS_REVISION)
    await session.execute(
        sa.text(
            "WITH stored AS (INSERT INTO lesson (tutor_id, scheduled_start, duration_minutes) "
            "VALUES (:tutor, :at, 60) RETURNING id) "
            "INSERT INTO lesson_attendance "
            "(lesson_id, tutor_student_id, status, chargeable, notified, created_at) "
            "SELECT id, :student, 'ABSENT', false, true, :at FROM stored"
        ),
        {"tutor": entry.tutor_id, "student": entry.id, "at": MARKED_AT},
    )
    await session.commit()
    new = "SELECT tutor_student_id, chargeable, notified, created_at FROM lesson_absence"
    old = "SELECT tutor_student_id, chargeable, notified, created_at, status FROM lesson_attendance"
    absence = (entry.id, False, True, MARKED_AT)

    for revision, query, expected in (
        ("head", new, absence),
        (PREVIOUS_REVISION, old, (*absence, "ABSENT")),
        ("head", new, absence),
    ):
        alembic("upgrade" if revision == "head" else "downgrade", revision)

        assert tuple((await session.execute(sa.text(query))).one()) == expected
        await session.commit()
