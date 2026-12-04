from lumen.core.errors import InvalidInputError
from lumen.core.schemas.pagination import PageRequest, PageResponse
from lumen.finance.domain.entities import Payment
from lumen.finance.domain.interfaces.repositories import PaymentRepository
from lumen.finance.domain.value_objects import PaymentFilter
from lumen.shared.domain.ids import UserId


class GetPaymentsUseCase:
    def __init__(self, payment_repo: PaymentRepository) -> None:
        self.payment_repo = payment_repo

    async def __call__(
        self, tutor_id: UserId, payment_filter: PaymentFilter, page_request: PageRequest
    ) -> PageResponse[Payment]:
        start, end = payment_filter.start, payment_filter.end
        if start is not None and end is not None and start > end:
            raise InvalidInputError("Range start must not be after its end")

        total = await self.payment_repo.count_by_tutor(tutor_id, payment_filter)
        payments = await self.payment_repo.list_by_tutor(
            tutor_id, payment_filter, page_request.limit, page_request.offset
        )
        return PageResponse.of(payments, page_request, total)
