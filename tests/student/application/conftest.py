from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from lumen.core.db.uow import UnitOfWork
from lumen.core.email import EmailSender
from lumen.core.outbox import Outbox
from lumen.identity.application.users import UserSummary
from lumen.identity.domain.ports import UserRepository
from lumen.identity.domain.user import Role, User
from lumen.student.domain.invitation import StudentInvitation, hash_token
from lumen.student.domain.ports import StudentInvitationRepository, TutorStudentRepository


@pytest.fixture
def tutor_student_repo() -> AsyncMock:
    repo = AsyncMock(spec=TutorStudentRepository)
    repo.exists.return_value = False
    return repo


@pytest.fixture
def make_student():
    def build(**overrides) -> User:
        defaults = {
            "id": uuid4(),
            "full_name": "John Doe",
            "email": "john@lumen.io",
            "password_hash": "hashed",
            "role": Role.STUDENT,
        }
        return User(**(defaults | overrides))

    return build


@pytest.fixture
def student_user(make_student, student_id) -> User:
    return make_student(id=student_id)


@pytest.fixture
def user_repo(student_user) -> AsyncMock:
    repo = AsyncMock(spec=UserRepository)
    repo.get_by_id.return_value = student_user
    repo.get_by_email.return_value = student_user
    repo.get_by_ids.return_value = [student_user]
    return repo


@pytest.fixture
def get_users(student_user) -> AsyncMock:
    return AsyncMock(return_value=[UserSummary.of(student_user)])


@pytest.fixture
def uow() -> AsyncMock:
    return AsyncMock(spec=UnitOfWork)


@pytest.fixture
def invitation_repo() -> AsyncMock:
    repo = AsyncMock(spec=StudentInvitationRepository)
    repo.get_pending.return_value = None
    return repo


@pytest.fixture
def outbox() -> AsyncMock:
    return AsyncMock(spec=Outbox)


@pytest.fixture
def email_sender() -> AsyncMock:
    return AsyncMock(spec=EmailSender)


@pytest.fixture
def tutor_user(make_student, tutor_id) -> User:
    return make_student(
        id=tutor_id, full_name="Iryna Melnyk", email="iryna@lumen.io", role=Role.TUTOR
    )


@pytest.fixture
def make_invitation(tutor_id):
    def build(**overrides) -> StudentInvitation:
        defaults = {
            "tutor_id": tutor_id,
            "email": "john@lumen.io",
            "token_hash": hash_token("issued-token"),
        }
        return StudentInvitation(**(defaults | overrides))

    return build
