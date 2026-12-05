from unittest.mock import AsyncMock

import pytest

from lumen.core.db.uow import UnitOfWork
from lumen.finance.domain.interfaces.repositories import PaymentRepository
from lumen.identity.domain.entities import User
from lumen.identity.domain.enums import Role


@pytest.fixture
def uow() -> AsyncMock:
    return AsyncMock(spec=UnitOfWork)


@pytest.fixture
def payment_repo(payment) -> AsyncMock:
    repo = AsyncMock(spec=PaymentRepository)
    repo.get_by_id.return_value = payment
    repo.list_by_tutor.return_value = [payment]
    repo.count_by_tutor.return_value = 1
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
