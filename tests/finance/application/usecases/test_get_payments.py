from datetime import date

import pytest

from lumen.core.errors import InvalidInputError
from lumen.core.schemas.pagination import PageRequest
from lumen.finance.application.usecases import GetPaymentsUseCase
from lumen.finance.domain.enums import PaymentMethod
from lumen.finance.domain.value_objects import PaymentFilter


@pytest.fixture
def use_case(payment_repo) -> GetPaymentsUseCase:
    return GetPaymentsUseCase(payment_repo)


class TestGetPayments:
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

        await use_case(tutor_id, day, PageRequest())

        payment_repo.list_by_tutor.assert_awaited_once()

    async def test_rejects_an_inverted_range(self, use_case, payment_repo, tutor_id):
        inverted = PaymentFilter(start=date(2026, 11, 30), end=date(2026, 11, 1))

        with pytest.raises(InvalidInputError):
            await use_case(tutor_id, inverted, PageRequest())

        payment_repo.list_by_tutor.assert_not_awaited()
