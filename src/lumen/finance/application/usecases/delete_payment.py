from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import ResourceNotFoundError
from lumen.finance.domain.interfaces.repositories import PaymentRepository
from lumen.shared.domain.ids import PaymentId, UserId


class DeletePaymentUseCase:
    def __init__(self, uow: UnitOfWork, payment_repo: PaymentRepository) -> None:
        self.uow = uow
        self.payment_repo = payment_repo

    async def __call__(self, tutor_id: UserId, payment_id: PaymentId) -> None:
        payment = await self.payment_repo.get_by_id(payment_id)
        if payment is None or payment.tutor_id != tutor_id:
            raise ResourceNotFoundError("Payment", payment_id)

        await self.payment_repo.delete(payment_id)
        await self.uow.commit()
