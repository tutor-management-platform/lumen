import pytest

from lumen.core.errors import ResourceNotFoundError
from lumen.finance.application.payments import DeletePaymentUseCase


@pytest.fixture
def use_case(uow, payment_repo) -> DeletePaymentUseCase:
    return DeletePaymentUseCase(uow, payment_repo)


class TestDeletePayment:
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
