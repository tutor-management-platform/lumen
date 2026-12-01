from datetime import date
from decimal import Decimal
from typing import Annotated, Self

from pydantic import Field

from lumen.core.schemas.base import BaseSchema, UtcTimestamp
from lumen.finance.application.dto import RecordPaymentCommand
from lumen.finance.domain.entities import MAX_NOTE_LENGTH, Payment
from lumen.finance.domain.enums import PaymentMethod
from lumen.shared.domain.ids import PaymentId, TutorStudentId
from lumen.shared.domain.value_objects import CurrencyCode, Money, MoneyAmount


class RecordPaymentRequest(BaseSchema):
    tutor_student_id: TutorStudentId
    amount: Annotated[MoneyAmount, Field(gt=0)]
    currency: CurrencyCode
    method: PaymentMethod
    paid_on: date
    note: str | None = Field(default=None, max_length=MAX_NOTE_LENGTH)

    def to_command(self) -> RecordPaymentCommand:
        return RecordPaymentCommand(
            tutor_student_id=self.tutor_student_id,
            amount=Money(amount=self.amount, currency=self.currency),
            method=self.method,
            paid_on=self.paid_on,
            note=self.note or None,
        )


class PaymentResponse(BaseSchema):
    id: PaymentId
    tutor_student_id: TutorStudentId
    amount: Decimal
    currency: str
    method: PaymentMethod
    paid_on: date
    note: str | None
    created_at: UtcTimestamp

    @classmethod
    def of(cls, payment: Payment) -> Self:
        return cls(
            id=payment.id,
            tutor_student_id=payment.tutor_student_id,
            amount=payment.amount.amount,
            currency=payment.amount.currency,
            method=payment.method,
            paid_on=payment.paid_on,
            note=payment.note,
            created_at=payment.created_at,
        )
