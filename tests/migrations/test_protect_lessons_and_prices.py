from datetime import UTC, datetime, timedelta

import pytest
import sqlalchemy as sa

from lumen.identity.domain.user import Role, User
from lumen.identity.infrastructure.repositories import SqlAlchemyUserRepository
from lumen.shared.domain.ids import UserId

PREVIOUS_REVISION = "e5b1c93d7a42"
START = datetime(2026, 9, 1, 17, 0, tzinfo=UTC)


@pytest.fixture
async def tutor_id(session) -> UserId:
    tutor = User(email="tutor@lumen.io", password_hash="hashed", full_name="Ada", role=Role.TUTOR)
    await SqlAlchemyUserRepository(session).create(tutor)
    await session.commit()
    return UserId(tutor.id)


@pytest.fixture
def insert(session, tutor_id):
    async def run(table: str, **values):
        row = {"tutor_id": tutor_id} | values
        statement = sa.insert(sa.table(table, *map(sa.column, row))).values(row)
        row_id = await session.scalar(statement.returning(sa.column("id")))
        await session.commit()
        return row_id

    return run


# GIVEN a broken price in each of the five tables, and a lesson with a correct price
# WHEN the migration runs
# THEN it fails, names the broken rows only, hides the id of the user and changes no price
async def test_names_the_rows_with_a_broken_price(session, alembic, insert, tutor_id):
    alembic("downgrade", PREVIOUS_REVISION)
    lesson = {"scheduled_start": START, "duration_minutes": 60}
    broken = {
        "workspace": await insert("workspace", name="Math", lesson_price=-1, currency="PLN"),
        "lesson": await insert("lesson", **lesson, price=100),
        "lesson_series": await insert(
            "lesson_series",
            rrule="FREQ=WEEKLY;BYDAY=TU",
            dtstart=START,
            timezone="Europe/Warsaw",
            duration_minutes=60,
            currency="PLN",
        ),
        "tutor_student": await insert(
            "tutor_student", student_id=tutor_id, custom_lesson_price=100
        ),
    }
    correct = await insert(
        "lesson", **lesson | {"scheduled_start": START + timedelta(days=1)}, price=0, currency="PLN"
    )

    await session.execute(
        sa.text("INSERT INTO tutor_profile (user_id, default_lesson_price) VALUES (:tutor, -1)"),
        {"tutor": tutor_id},
    )
    await session.commit()

    result = alembic("upgrade", "head", check=False)

    assert result.returncode != 0
    assert "these rows have a negative price" in result.stderr
    assert "  tutor_profile WHERE default_lesson_price < 0, 1 rows" in result.stderr
    assert str(tutor_id) not in result.stdout + result.stderr
    for table, row_id in broken.items():
        assert f"  {table} {row_id}" in result.stderr
    assert str(correct) not in result.stderr
    assert await session.scalar(sa.text("SELECT lesson_price FROM workspace")) == -1


# GIVEN a lesson of a class
# WHEN the migration is taken back and the class is deleted
# THEN the lesson stays without a class, as before the migration
async def test_detaches_the_lesson_again_after_a_downgrade(session, alembic, insert):
    workspace_id = await insert("workspace", name="Math")
    await insert("lesson", workspace_id=workspace_id, scheduled_start=START, duration_minutes=60)

    alembic("downgrade", PREVIOUS_REVISION)
    await session.execute(sa.text("DELETE FROM workspace"))

    assert (await session.execute(sa.text("SELECT workspace_id FROM lesson"))).scalar_one() is None
