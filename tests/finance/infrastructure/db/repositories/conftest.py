import pytest

from lumen.finance.infrastructure.db.repositories import SqlAlchemyPaymentRepository
from lumen.identity.domain.entities import User
from lumen.identity.domain.enums import Role
from lumen.identity.infrastructure.db.repositories import SqlAlchemyUserRepository
from lumen.shared.domain.ids import TutorStudentId, UserId
from lumen.student.domain.entities import TutorStudent
from lumen.student.infrastructure.db.repositories import SqlAlchemyTutorStudentRepository


@pytest.fixture
def payments(session) -> SqlAlchemyPaymentRepository:
    return SqlAlchemyPaymentRepository(session)


@pytest.fixture
async def stored_users(session):
    users = SqlAlchemyUserRepository(session)

    async def build(email: str, role: Role) -> UserId:
        user = User(email=email, password_hash="hashed", full_name="Ada Lovelace", role=role)
        await users.create(user)
        return UserId(user.id)

    return build


@pytest.fixture
async def tutor_id(stored_users) -> UserId:
    return await stored_users("tutor@lumen.io", Role.TUTOR)


@pytest.fixture
async def other_tutor_id(stored_users) -> UserId:
    return await stored_users("eve@lumen.io", Role.TUTOR)


@pytest.fixture
async def stored_roster_entries(session, stored_users, tutor_id):
    roster = SqlAlchemyTutorStudentRepository(session)

    async def build(email: str, owner: UserId | None = None) -> TutorStudentId:
        student_id = await stored_users(email, Role.STUDENT)
        entry = TutorStudent(tutor_id=owner or tutor_id, student_id=student_id)
        await roster.create(entry)
        return entry.id

    return build


@pytest.fixture
async def tutor_student_id(stored_roster_entries) -> TutorStudentId:
    return await stored_roster_entries("john@lumen.io")
