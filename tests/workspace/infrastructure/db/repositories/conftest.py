import pytest

from lumen.identity.domain.entities import User
from lumen.identity.domain.enums import Role
from lumen.identity.infrastructure.db.repositories import SqlAlchemyUserRepository
e,tfrom lumen.material.infrastructure.db.repositories import SqlAlchemyMaterialRepository
from lumen.shared.domain.ids import UserId
from lumen.student.domain.entities import TutorStudent
from lumen.student.infrastructure.db.repositories import SqlAlchemyTutorStudentRepository
from lumen.workspace.infrastructure.db.repositories import (
    SqlAlchemyWorkspaceMaterialRepository,
    SqlAlchemyWorkspaceMembershipRepository,
    SqlAlchemyWorkspaceRepository,
)


@pytest.fixture
def workspaces(session) -> SqlAlchemyWorkspaceRepository:
    return SqlAlchemyWorkspaceRepository(session)


@pytest.fixture
def memberships(session) -> SqlAlchemyWorkspaceMembershipRepository:
    return SqlAlchemyWorkspaceMembershipRepository(session)


@pytest.fixture
def materials(session) -> SqlAlchemyMaterialRepository:
    return SqlAlchemyMaterialRepository(session)


@pytest.fixture
def attachments(session) -> SqlAlchemyWorkspaceMaterialRepository:
    return SqlAlchemyWorkspaceMaterialRepository(session)


@pytest.fixture
async def stored_users(session):
    users = SqlAlchemyUserRepository(session)

    async def build(email: str, role: Role) -> User:
        user = User(email=email, password_hash="hashed", full_name="Ada Lovelace", role=role)
        await users.create(user)
        return user

    return build


@pytest.fixture
async def tutor_id(stored_users) -> UserId:
    return UserId((await stored_users("tutor@lumen.io", Role.TUTOR)).id)


@pytest.fixture
async def other_tutor_id(stored_users) -> UserId:
    return UserId((await stored_users("eve@lumen.io", Role.TUTOR)).id)


@pytest.fixture
async def student_id(stored_users) -> UserId:
    return UserId((await stored_users("student@lumen.io", Role.STUDENT)).id)


@pytest.fixture
async def other_student_id(stored_users) -> UserId:
    return UserId((await stored_users("student2@lumen.io", Role.STUDENT)).id)


@pytest.fixture
async def stored_roster_entries(session):
    roster = SqlAlchemyTutorStudentRepository(session)

    async def build(tutor_id: UserId, student_id: UserId) -> TutorStudent:
        entry = TutorStudent(tutor_id=tutor_id, student_id=student_id)
        await roster.create(entry)
        return entry

    return build


@pytest.fixture
async def roster_entry(stored_roster_entries, tutor_id, student_id) -> TutorStudent:
    return await stored_roster_entries(tutor_id, student_id)


@pytest.fixture
async def other_roster_entry(stored_roster_entries, tutor_id, other_student_id) -> TutorStudent:
    return await stored_roster_entries(tutor_id, other_student_id)
