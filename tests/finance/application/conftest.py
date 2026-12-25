from unittest.mock import AsyncMock

import pytest

from lumen.core.db.uow import UnitOfWork
from lumen.finance.domain.ports import PaymentRepository
from lumen.identity.domain.user import Role, User
from lumen.shared.pagination import Page


@pytest.fixture
def uow() -> AsyncMock:
    return AsyncMock(spec=UnitOfWork)


@pytest.fixture
def payment_repo(payment) -> AsyncMock:
    repo = AsyncMock(spec=PaymentRepository)
    repo.get_for_tutor.return_value = payment
    repo.list_for_tutor.return_value = Page(items=[payment], total=1)
    repo.totals_by_student.return_value = []
    repo.totals_by_month.return_value = []
    return repo


@pytest.fixture
def tutor(tutor_id) -> User:
    return User(
        id=tutor_id,
        email="ada@lumen.io",
        password_hash="hashed",
        full_name="Ada Lovelace",
        role=Role.TUTOR,
    )


@pytest.fixture
def get_user(tutor) -> AsyncMock:
    return AsyncMock(return_value=tutor)
