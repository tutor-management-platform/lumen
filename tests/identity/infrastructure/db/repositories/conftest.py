import pytest

from lumen.identity.domain.user import Role, User
from lumen.identity.infrastructure.repositories import (
    SqlAlchemyTutorProfileRepository,
    SqlAlchemyUserRepository,
)


@pytest.fixture
def users(session) -> SqlAlchemyUserRepository:
    return SqlAlchemyUserRepository(session)


@pytest.fixture
def profiles(session) -> SqlAlchemyTutorProfileRepository:
    return SqlAlchemyTutorProfileRepository(session)


@pytest.fixture
def make_stored_user():
    def build(email: str = "tutor@lumen.io") -> User:
        return User(email=email, password_hash="hashed", full_name="Ada Lovelace", role=Role.TUTOR)

    return build
