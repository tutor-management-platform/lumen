from datetime import UTC, datetime

from lumen.identity.domain.entities import User
from lumen.identity.domain.enums import Role
from lumen.identity.infrastructure.db.repositories import SqlAlchemyUserRepository
from lumen.scheduling.domain.entities import Lesson
from lumen.scheduling.infrastructure.db.repositories import SqlAlchemyLessonRepository
from lumen.shared.domain.ids import UserId

OVERLAP_REVISION = "b7d41e9c2a5f"
START = datetime(2026, 9, 1, 17, 0, tzinfo=UTC)


async def test_names_the_lessons_that_already_overlap(session, alembic):
    alembic("downgrade", OVERLAP_REVISION)
    alembic("downgrade", f"{OVERLAP_REVISION}@-1")
    tutor = User(email="tutor@lumen.io", password_hash="hashed", full_name="Ada", role=Role.TUTOR)
    await SqlAlchemyUserRepository(session).create(tutor)
    lessons = SqlAlchemyLessonRepository(session)
    first = Lesson(tutor_id=UserId(tutor.id), scheduled_start=START, duration_minutes=60)
    second = Lesson(tutor_id=UserId(tutor.id), scheduled_start=START, duration_minutes=30)
    await lessons.create(first)
    await lessons.create(second)
    await session.commit()

    result = alembic("upgrade", "head", check=False)

    assert result.returncode != 0
    assert "1 pairs already overlap" in result.stderr
    assert str(first.id) in result.stderr
    assert str(second.id) in result.stderr
