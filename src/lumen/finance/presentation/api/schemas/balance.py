from datetime import date
from decimal import Decimal
from typing import Self

from lumen.core.schemas.base import BaseSchema
from lumen.finance.domain.value_objects import Balance
from lumen.shared.domain.ids import TutorStudentId


class BalanceResponse(BaseSchema):
    tutor_student_id: TutorStudentId
    currency: str
    charged: Decimal
    paid: Decimal
    balance: Decimal
    last_charged_on: date | None
    last_paid_on: date | None

    @classmethod
    def of(cls, row: Balance) -> Self:
        return cls(
            tutor_student_id=row.tutor_student_id,
            currency=row.currency,
            charged=row.charged,
            paid=row.paid,
            balance=row.balance,
            last_charged_on=row.last_charged_on,
            last_paid_on=row.last_paid_on,
        )
