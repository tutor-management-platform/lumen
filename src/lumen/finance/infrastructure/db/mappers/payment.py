from typing import Any

from lumen.core.db.mapper import BaseMapper
from lumen.finance.domain.entities import Payment
from lumen.finance.domain.enums import PaymentMethod
from lumen.finance.infrastructure.db.models import PaymentModel
from lumen.shared.domain.value_objects import Money


class PaymentMapper(BaseMapper[Payment, PaymentModel]):
    def __init__(self) -> None:
        super().__init__(Payment, PaymentModel)

    def to_domain(self, model: PaymentModel) -> Payment:
        return Payment(
            id=model.id,
            tutor_id=model.tutor_id,
            tutor_student_id=model.tutor_student_id,
            amount=Money(amount=model.amount, currency=model.currency),
            method=PaymentMethod(model.method),
            paid_on=model.paid_on,
            note=model.note,
            created_at=model.created_at,
        )

    def to_dict(self, entity: Payment) -> dict[str, Any]:
        return super().to_dict(entity) | {
            "amount": entity.amount.amount,
            "currency": entity.amount.currency,
            "method": entity.method.value,
        }


payment_mapper = PaymentMapper()
