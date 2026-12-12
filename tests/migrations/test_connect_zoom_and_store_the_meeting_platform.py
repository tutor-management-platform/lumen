from datetime import UTC, datetime, timedelta

import sqlalchemy as sa

from lumen.identity.domain.entities import User
from lumen.identity.domain.enums import Role
from lumen.identity.infrastructure.db.repositories import SqlAlchemyUserRepository

PREVIOUS_REVISION = "c4f8a1d2e9b7"
START = datetime(2026, 9, 1, 17, 0, tzinfo=UTC)


async def create_tutor(session) -> User:
    tutor = User(email="tutor@lumen.io", password_hash="hashed", full_name="Ada", role=Role.TUTOR)
    await SqlAlchemyUserRepository(session).create(tutor)
    await session.commit()
    return tutor


async def test_marks_every_stored_meet_space_as_google_meet(session, alembic):
    alembic("downgrade", PREVIOUS_REVISION)
    tutor = await create_tutor(session)
    await session.execute(
        sa.text(
            "INSERT INTO lesson (tutor_id, scheduled_start, duration_minutes, meeting_url, "
            "google_meet_space) VALUES (:tutor, :start, 60, :url, :space), "
            "(:tutor, :later, 30, 'https://zoom.us/j/1', NULL)"
        ),
        {
            "tutor": tutor.id,
            "start": START,
            "later": START + timedelta(hours=2),
            "url": "https://meet.google.com/abc-mnop-xyz",
            "space": "spaces/jQCFfuBOdN5z",
        },
    )
    await session.commit()

    alembic("upgrade", "head")

    rows = (
        await session.execute(
            sa.text(
                "SELECT meeting_platform, meeting_id FROM lesson ORDER BY duration_minutes DESC"
            )
        )
    ).all()
    assert [tuple(row) for row in rows] == [("GOOGLE_MEET", "spaces/jQCFfuBOdN5z"), (None, None)]


async def test_drops_zoom_data_on_the_way_down(session, alembic):
    tutor = await create_tutor(session)
    await session.execute(
        sa.text(
            "INSERT INTO lesson (tutor_id, scheduled_start, duration_minutes, meeting_url, "
            "meeting_platform, meeting_id) VALUES (:tutor, :start, 60, :url, 'ZOOM', '857460')"
        ),
        {"tutor": tutor.id, "start": START, "url": "https://us05web.zoom.us/j/857460"},
    )
    await session.execute(
        sa.text(
            "INSERT INTO oauth_connection (user_id, provider, provider_user_id) "
            "VALUES (:tutor, 'ZOOM', 'KDcuGIm1QgePTO8WbOqwIQ')"
        ),
        {"tutor": tutor.id},
    )
    await session.commit()

    alembic("downgrade", PREVIOUS_REVISION)

    space = (await session.execute(sa.text("SELECT google_meet_space FROM lesson"))).scalar_one()
    connections = (
        await session.execute(sa.text("SELECT count(*) FROM oauth_connection"))
    ).scalar_one()
    assert space is None
    assert connections == 0
