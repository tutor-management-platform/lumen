import pytest

from lumen.identity.domain.entities import User
from lumen.identity.domain.enums import Role
from lumen.identity.infrastructure.db.repositories import SqlAlchemyUserRepository
from lumen.material.infrastructure.db.models import MaterialCategoryModel, MaterialModel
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
def make_category(tutor_id):
    def build(**overrides) -> MaterialCategoryModel:
        defaults = {"tutor_id": tutor_id, "name": "Grammar"}
        return MaterialCategoryModel(**(defaults | overrides))

    return build


@pytest.fixture
def make_material(tutor_id):
    def build(**overrides) -> MaterialModel:
        defaults = {
            "tutor_id": tutor_id,
            "title": "Present perfect",
            "file_name": "present-perfect.pdf",
            "mime_type": "application/pdf",
            "file_size_bytes": 24_576,
            "s3_object_key": "tutors/ada/present-perfect.pdf",
        }
        return MaterialModel(**(defaults | overrides))

    return build


@pytest.fixture
async def stored_category(session, make_category) -> MaterialCategoryModel:
    category = make_category()
    session.add(category)
    await session.flush()
    return category
