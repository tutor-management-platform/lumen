import pytest

from lumen.identity.domain.entities import User
from lumen.identity.domain.enums import Role
from lumen.identity.infrastructure.db.repositories import SqlAlchemyUserRepository
from lumen.material.infrastructure.repositories import (
    SqlAlchemyMaterialCategoryRepository,
    SqlAlchemyMaterialRepository,
)
from lumen.shared.domain.ids import UserId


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
def materials(session) -> SqlAlchemyMaterialRepository:
    return SqlAlchemyMaterialRepository(session)


@pytest.fixture
def categories(session) -> SqlAlchemyMaterialCategoryRepository:
    return SqlAlchemyMaterialCategoryRepository(session)
