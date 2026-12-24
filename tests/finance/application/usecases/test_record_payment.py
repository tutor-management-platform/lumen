from datetime import timedelta
from decimal import Decimal
from unittest.mock import AsyncMock

import pytest

from lumen.core.errors import InvalidInputError, ResourceNotFoundError
from lumen.finance.application.dto import RecordPaymentCommand
from lumen.finance.application.usecases import RecordPaymentUseCase
from lumen.finance.domain.enums import PaymentMethod
from lumen.shared.domain.mixins import utcnow
from lumen.shared.domain.value_objects import Money

AMOUNT = Money(amount=Decimal("200.00"), currency="PLN")


@pytest.fixture
def get_student() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def user_repo(tutor) -> AsyncMock:
    repo = AsyncMock()
    repo.get_by_id.return_value = tutor
    return repo


@pytest.fixture
def use_case(uow, payment_repo, get_student, user_repo) -> RecordPaymentUseCase:
    return RecordPaymentUseCase(uow, payment_repo, get_student, user_repo)


@pytest.fixture
def make_command(tutor_student_id):
    def build(**overrides) -> RecordPaymentCommand:
        defaults = {
            "tutor_student_id": tutor_student_id,
            "amount": AMOUNT,
            "method": PaymentMethod.BANK_TRANSFER,
            "paid_on": utcnow().date() - timedelta(days=1),
        }
        return RecordPaymentCommand(**(defaults | overrides))

    return build


class TestRecordPayment:
    async def test_stores_the_payment_for_the_tutors_own_student(
        self, use_case, get_student, payment_repo, uow, tutor_id, tutor_student_id, make_command
    ):
        command = make_command(note="for November")

        payment = await use_case(tutor_id, command)

        assert (
            payment.tutor_id,
            payment.tutor_student_id,
            payment.amount,
            payment.method,
            payment.paid_on,
            payment.note,
        ) == (
            tutor_id,
            tutor_student_id,
            AMOUNT,
            PaymentMethod.BANK_TRANSFER,
            command.paid_on,
            "for November",
        )
        get_student.assert_awaited_once_with(tutor_id, tutor_student_id)
        payment_repo.create.assert_awaited_once_with(payment)
        uow.commit.assert_awaited_once()

    async def test_rejects_another_tutors_student(
        self, use_case, get_student, payment_repo, uow, tutor_id, make_command
    ):
        get_student.side_effect = ResourceNotFoundError("TutorStudent", "x")

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, make_command())

        payment_repo.create.assert_not_awaited()
        uow.commit.assert_not_awaited()

    async def test_rejects_an_unknown_tutor(
        self, use_case, user_repo, payment_repo, tutor_id, make_command
    ):
        user_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, make_command())

        payment_repo.create.assert_not_awaited()

    async def test_accepts_today(self, use_case, tutor, tutor_id, make_command):
        today = utcnow().astimezone(tutor.timezone).date()

        payment = await use_case(tutor_id, make_command(paid_on=today))

        assert payment.paid_on == today

    async def test_rejects_a_future_date(
        self, use_case, tutor, payment_repo, tutor_id, make_command
    ):
        tomorrow = utcnow().astimezone(tutor.timezone).date() + timedelta(days=1)

        with pytest.raises(InvalidInputError, match="future"):
            await use_case(tutor_id, make_command(paid_on=tomorrow))

        payment_repo.create.assert_not_awaited()
