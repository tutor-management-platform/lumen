from datetime import UTC, datetime

import sqlalchemy as sa

from lumen.identity.domain.entities import User
from lumen.identity.domain.enums import Role
from lumen.identity.infrastructure.db.repositories import SqlAlchemyUserRepository

OVERLAP_REVISION = "b7d41e9c2a5f"
START = datetime(2026, 9, 1, 17, 0, tzinfo=UTC)


async def test_names_the_lessons_that_already_overlap(session, alembic):
    tutor = User(email="tutor@lumen.io", password_hash="hashed", full_name="Ada", role=Role.TUTOR)
    await SqlAlchemyUserRepository(session).create(tutor)
    await session.commit()
    alembic("downgrade", OVERLAP_REVISION)
    alembic("downgrade", f"{OVERLAP_REVISION}@-1")
    first, second = (
        await session.execute(
            sa.text(
                "INSERT INTO lesson (tutor_id, scheduled_start, duration_minutes) "
                "VALUES (:tutor, :start, 60), (:tutor, :start, 30) RETURNING id"
            ),
            {"tutor": tutor.id, "start": START},
        )
    ).scalars()
    await session.commit()

    result = alembic("upgrade", "head", check=False)

    assert result.returncode != 0
    assert "1 pairs already overlap" in result.stderr
    assert str(first) in result.stderr
    assert str(second) in result.stderr
