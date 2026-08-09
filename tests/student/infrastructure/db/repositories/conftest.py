import pytest

from lumen.identity.domain.entities import User
from lumen.identity.domain.enums import Role
from lumen.identity.infrastructure.db.repositories import SqlAlchemyUserRepository
from lumen.shared.domain.ids import StudentId, TutorId
from lumen.student.infrastructure.db.repositories import SqlAlchemyTutorStudentRepository


@pytest.fixture
def roster(session) -> SqlAlchemyTutorStudentRepository:
    return SqlAlchemyTutorStudentRepository(session)


@pytest.fixture
async def stored_users(session):
    users = SqlAlchemyUserRepository(session)

    async def build(email: str, role: Role) -> User:
        user = User(email=email, password_hash="hashed", full_name="Ada Lovelace", role=role)
        await users.create(user)
        return user

    return build


@pytest.fixture
async def tutor_id(stored_users) -> TutorId:
    return TutorId((await stored_users("tutor@lumen.io", Role.TUTOR)).id)


@pytest.fixture
async def student_id(stored_users) -> StudentId:
    return StudentId((await stored_users("student@lumen.io", Role.STUDENT)).id)
