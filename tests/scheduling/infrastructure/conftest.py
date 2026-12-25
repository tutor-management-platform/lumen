from datetime import UTC, datetime

import pytest

from lumen.identity.domain.entities import User
from lumen.identity.domain.enums import Role
from lumen.identity.infrastructure.db.repositories import SqlAlchemyUserRepository
from lumen.scheduling.domain.lesson import Lesson
from lumen.scheduling.infrastructure.repositories.lesson import SqlAlchemyLessonRepository
from lumen.shared.domain.ids import UserId
from lumen.workspace.domain.workspace import Workspace
from lumen.workspace.infrastructure.repositories.workspace import SqlAlchemyWorkspaceRepository

SCHEDULED_START = datetime(2026, 9, 1, 17, 0, tzinfo=UTC)


@pytest.fixture
def lessons(session) -> SqlAlchemyLessonRepository:
    return SqlAlchemyLessonRepository(session)


@pytest.fixture
async def stored_users(session):
    users = SqlAlchemyUserRepository(session)

    async def build(email: str) -> User:
        user = User(email=email, password_hash="hashed", full_name="Ada Lovelace", role=Role.TUTOR)
        await users.create(user)
        return user

    return build


@pytest.fixture
async def tutor_id(stored_users) -> UserId:
    return UserId((await stored_users("tutor@lumen.io")).id)


@pytest.fixture
async def other_tutor_id(stored_users) -> UserId:
    return UserId((await stored_users("eve@lumen.io")).id)


@pytest.fixture
async def workspace(session, tutor_id) -> Workspace:
    workspace = Workspace(tutor_id=tutor_id, name="Math")
    await SqlAlchemyWorkspaceRepository(session).create(workspace)
    return workspace


@pytest.fixture
def make_lesson(tutor_id):
    def build(**overrides) -> Lesson:
        defaults = {
            "tutor_id": tutor_id,
            "scheduled_start": SCHEDULED_START,
            "duration_minutes": 60,
        }
        return Lesson(**(defaults | overrides))

    return build


@pytest.fixture
def lesson(make_lesson) -> Lesson:
    return make_lesson()
