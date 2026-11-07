import logging
from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import async_sessionmaker

from lumen.identity.domain.entities import User
from lumen.identity.domain.enums import Role
from lumen.identity.infrastructure import jobs
from lumen.identity.infrastructure.db.repositories import SqlAlchemyUserRepository
from lumen.identity.infrastructure.jobs import build_scheduler, purge_deactivated_users
from lumen.material.infrastructure.db.models import MaterialCategoryModel, MaterialModel
from lumen.scheduling.infrastructure.db.models import LessonModel
from lumen.student.infrastructure.db.models import TutorStudentModel
from lumen.workspace.infrastructure.db.models import WorkspaceModel

NOW = datetime(2026, 11, 8, 3, 0, tzinfo=UTC)
RETENTION = timedelta(days=30)
PAST_RETENTION = NOW - RETENTION - timedelta(minutes=1)


@pytest.fixture(autouse=True)
def frozen_clock(monkeypatch):
    monkeypatch.setattr(jobs, "utcnow", lambda: NOW)


@pytest.fixture
def users(session) -> SqlAlchemyUserRepository:
    return SqlAlchemyUserRepository(session)


@pytest.fixture
def session_factory(session):
    return async_sessionmaker(session.bind, expire_on_commit=False)


@pytest.fixture
def store(session, users):
    async def save(email: str, deactivated_at: datetime | None = None) -> User:
        user = User(
            email=email,
            password_hash="hashed",
            full_name="Ada Lovelace",
            role=Role.TUTOR,
            deactivated_at=deactivated_at,
        )
        await users.create(user)
        await session.commit()
        return user

    return save


async def purge(session_factory) -> int:
    return await purge_deactivated_users(session_factory, RETENTION)


class TestPurgeDeactivatedUsers:
    async def test_purges_only_accounts_past_the_retention_window(
        self, session_factory, store, users
    ):
        expired = await store("expired@lumen.io", PAST_RETENTION)
        recent = await store("recent@lumen.io", NOW - RETENTION + timedelta(minutes=1))
        active = await store("active@lumen.io")

        assert await purge(session_factory) == 1

        assert await users.get_by_id(expired.id) is None
        assert await users.get_by_id(recent.id) is not None
        assert await users.get_by_id(active.id) is not None

    async def test_a_second_run_removes_nothing(self, session_factory, store):
        await store("expired@lumen.io", PAST_RETENTION)

        assert await purge(session_factory) == 1
        assert await purge(session_factory) == 0

    async def test_reactivating_inside_the_window_cancels_the_purge(
        self, session, session_factory, store, users
    ):
        user = await store("back@lumen.io", NOW - timedelta(days=1))
        user.reactivate()
        await users.update(user)
        await session.commit()

        assert await purge(session_factory) == 0
        assert await users.get_by_id(user.id) is not None

    async def test_logs_how_many_accounts_were_purged(self, session_factory, store, caplog):
        await store("expired@lumen.io", PAST_RETENTION)

        with caplog.at_level(logging.INFO, logger=jobs.__name__):
            await purge(session_factory)

        assert "Purged 1 deactivated users" in caplog.text

    async def test_skips_while_another_instance_is_purging(self, session_factory, store, users):
        expired = await store("expired@lumen.io", PAST_RETENTION)

        async with session_factory() as other_instance:
            await other_instance.execute(sa.select(sa.func.pg_advisory_xact_lock(jobs.PURGE_LOCK)))
            assert await purge(session_factory) == 0

        assert await users.get_by_id(expired.id) is not None

    async def test_removes_everything_the_tutor_owned(self, session, session_factory, store):
        tutor = await store("tutor@lumen.io", PAST_RETENTION)
        student = await store("student@lumen.io")
        await session.execute(
            sa.insert(TutorStudentModel).values(tutor_id=tutor.id, student_id=student.id)
        )
        await session.execute(sa.insert(WorkspaceModel).values(tutor_id=tutor.id, name="Algebra"))
        await session.execute(
            sa.insert(LessonModel).values(
                tutor_id=tutor.id, scheduled_start=NOW, duration_minutes=60
            )
        )
        await session.execute(
            sa.insert(MaterialCategoryModel).values(tutor_id=tutor.id, name="Maths")
        )
        await session.execute(
            sa.insert(MaterialModel).values(
                tutor_id=tutor.id,
                title="Notes",
                file_name="notes.pdf",
                mime_type="application/pdf",
                file_size_bytes=1_024,
                s3_object_key="materials/notes.pdf",
            )
        )
        await session.commit()

        await purge(session_factory)

        for model in (
            TutorStudentModel,
            WorkspaceModel,
            LessonModel,
            MaterialCategoryModel,
            MaterialModel,
        ):
            assert await session.scalar(sa.select(sa.func.count()).select_from(model)) == 0


class TestBuildScheduler:
    def test_schedules_the_purge_every_hour_with_the_configured_retention(self, settings):
        session_factory = MagicMock()

        [job] = build_scheduler(session_factory, settings).get_jobs()

        assert job.func is purge_deactivated_users
        assert job.trigger.interval == timedelta(hours=1)
        assert job.args == (session_factory, settings.deactivated_user_retention)
