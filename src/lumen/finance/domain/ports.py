from abc import abstractmethod
from datetime import date
from typing import Protocol

from lumen.finance.domain.balance import MonthTotal, PaymentTotal
from lumen.finance.domain.payment import Payment, PaymentFilter
from lumen.shared.domain.ids import PaymentId, UserId


class PaymentRepository(Protocol):
    @abstractmethod
    async def create(self, payment: Payment) -> None: ...

    @abstractmethod
    async def get_for_tutor(self, tutor_id: UserId, payment_id: PaymentId) -> Payment: ...

    @abstractmethod
    async def delete(self, payment_id: PaymentId) -> None: ...

    @abstractmethod
    async def list_by_tutor(
        self, tutor_id: UserId, payment_filter: PaymentFilter, limit: int, offset: int
    ) -> list[Payment]: ...

    @abstractmethod
    async def count_by_tutor(self, tutor_id: UserId, payment_filter: PaymentFilter) -> int: ...

    @abstractmethod
    async def totals_by_student(self, tutor_id: UserId) -> list[PaymentTotal]: ...

    @abstractmethod
    async def totals_by_month(self, tutor_id: UserId, since: date) -> list[MonthTotal]: ...
