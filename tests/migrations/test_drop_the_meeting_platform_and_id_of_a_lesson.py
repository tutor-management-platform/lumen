from datetime import UTC, datetime

import sqlalchemy as sa

from lumen.identity.domain.user import Role, User
from lumen.identity.infrastructure.repositories import SqlAlchemyUserRepository

PREVIOUS_REVISION = "a4d19c7e35f8"
MEET = "https://meet.google.com/abc-mnop-xyz"


# GIVEN a lesson with a link generated in Google Meet, stored before the migration
# WHEN the migration runs and is taken back
# THEN the link stays, and the platform and the id of the meeting are empty
async def test_keeps_the_link_of_a_generated_meeting(session, alembic):
    tutor = User(email="tutor@lumen.io", password_hash="hashed", full_name="Ada", role=Role.TUTOR)
    await SqlAlchemyUserRepository(session).create(tutor)
    await session.commit()
    alembic("downgrade", PREVIOUS_REVISION)
    await session.execute(
        sa.text(
            "INSERT INTO lesson (tutor_id, scheduled_start, duration_minutes, meeting_url, "
            "meeting_platform, meeting_id) "
            "VALUES (:tutor, :start, 60, :url, 'GOOGLE_MEET', 'spaces/jQCFfuBOdN5z')"
        ),
        {"tutor": tutor.id, "start": datetime(2026, 9, 1, 17, 0, tzinfo=UTC), "url": MEET},
    )
    await session.commit()

    alembic("upgrade", "head")
    alembic("downgrade", PREVIOUS_REVISION)

    lesson = await session.execute(
        sa.text("SELECT meeting_url, meeting_platform, meeting_id FROM lesson")
    )
    assert tuple(lesson.one()) == (MEET, None, None)
