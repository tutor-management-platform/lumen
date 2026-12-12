from datetime import UTC, datetime

import sqlalchemy as sa

PREVIOUS_REVISION = "53184a7c4e71"
START = datetime(2026, 9, 1, 17, 0, tzinfo=UTC)


async def test_names_the_lessons_that_already_overlap(session, alembic):
    alembic("downgrade", PREVIOUS_REVISION)
    tutor_id = (
        await session.execute(
            sa.text(
                'INSERT INTO "user" (email, password_hash, full_name, role) '
                "VALUES ('tutor@lumen.io', 'hashed', 'Ada', 'TUTOR') RETURNING id"
            )
        )
    ).scalar_one()
    first, second = (
        await session.execute(
            sa.text(
                "INSERT INTO lesson (tutor_id, scheduled_start, duration_minutes) "
                "VALUES (:tutor, :start, 60), (:tutor, :start, 30) RETURNING id"
            ),
            {"tutor": tutor_id, "start": START},
        )
    ).scalars()
    await session.commit()

    result = alembic("upgrade", "head", check=False)

    assert result.returncode != 0
    assert "1 pairs already overlap" in result.stderr
    assert str(first) in result.stderr
    assert str(second) in result.stderr
