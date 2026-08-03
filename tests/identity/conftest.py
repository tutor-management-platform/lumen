import pytest

from lumen.identity.domain.entities import User
from lumen.identity.domain.enums import Role


@pytest.fixture
def make_user():
    def build(**overrides) -> User:
        defaults = {
            "email": "tutor@lumen.io",
            "password_hash": "hashed",
            "full_name": "Ada Lovelace",
            "role": Role.TUTOR,
        }
        return User(**(defaults | overrides))

    return build


@pytest.fixture
def user(make_user) -> User:
    return make_user()
