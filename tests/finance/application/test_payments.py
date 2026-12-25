from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import AsyncMock

import pytest

from lumen.core.errors import InvalidInputError, ResourceNotFoundError
from lumen.finance.application.payments import (
    DeletePaymentUseCase,
    GetPaymentsUseCase,
    RecordPaymentCommand,
    RecordPaymentUseCase,
)
from lumen.finance.domain.payment import PaymentFilter, PaymentMethod
from lumen.shared.domain.mixins import utcnow
from lumen.shared.domain.value_objects import Money
from lumen.shared.pagination import PageRequest

AMOUNT = Money(amount=Decimal("200.00"), currency="PLN")


@pytest.fixture
def get_student() -> AsyncMock:
    return AsyncMock()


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
    @pytest.fixture
    def use_case(self, uow, payment_repo, get_student, get_user) -> RecordPaymentUseCase:
        return RecordPaymentUseCase(uow, payment_repo, get_student, get_user)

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


class TestGetPayments:
    @pytest.fixture
    def use_case(self, payment_repo) -> GetPaymentsUseCase:
        return GetPaymentsUseCase(payment_repo)

    async def test_pages_through_the_tutors_payments(
        self, use_case, payment_repo, payment, tutor_id, tutor_student_id
    ):
        payment_filter = PaymentFilter(
            tutor_student_id=tutor_student_id,
            start=date(2026, 11, 1),
            end=date(2026, 11, 30),
            method=PaymentMethod.CASH,
        )

        page = await use_case(tutor_id, payment_filter, PageRequest(page=1, size=10))

        assert page.content == [payment]
        assert page.total_elements == 1
        payment_repo.list_by_tutor.assert_awaited_once_with(tutor_id, payment_filter, 10, 10)
        payment_repo.count_by_tutor.assert_awaited_once_with(tutor_id, payment_filter)

    async def test_accepts_a_single_day(self, use_case, payment_repo, tutor_id):
        day = PaymentFilter(start=date(2026, 11, 5), end=date(2026, 11, 5))

        await use_case(tutor_id, day, PageRequest(page=0, size=20))

        payment_repo.list_by_tutor.assert_awaited_once()

    async def test_rejects_an_inverted_range(self, use_case, payment_repo, tutor_id):
        inverted = PaymentFilter(start=date(2026, 11, 30), end=date(2026, 11, 1))

        with pytest.raises(InvalidInputError):
            await use_case(tutor_id, inverted, PageRequest(page=0, size=20))

        payment_repo.list_by_tutor.assert_not_awaited()


class TestDeletePayment:
    @pytest.fixture
    def use_case(self, uow, payment_repo) -> DeletePaymentUseCase:
        return DeletePaymentUseCase(uow, payment_repo)

    async def test_removes_the_payment(self, use_case, payment_repo, uow, payment, tutor_id):
        await use_case(tutor_id, payment.id)

        payment_repo.delete.assert_awaited_once_with(payment.id)
        uow.commit.assert_awaited_once()

    async def test_rejects_an_unknown_payment(self, use_case, payment_repo, payment, tutor_id):
        payment_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, payment.id)

        payment_repo.delete.assert_not_awaited()

    async def test_rejects_another_tutors_payment(
        self, use_case, payment_repo, payment, other_tutor_id
    ):
        with pytest.raises(ResourceNotFoundError):
            await use_case(other_tutor_id, payment.id)

        payment_repo.delete.assert_not_awaited()
