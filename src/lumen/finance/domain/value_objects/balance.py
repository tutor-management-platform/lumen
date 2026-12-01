from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from lumen.shared.domain.ids import TutorStudentId


class PaymentTotal(BaseModel):
    model_config = ConfigDict(frozen=True)

    tutor_student_id: TutorStudentId
    currency: str
    paid: Decimal
    last_paid_on: date


class Balance(BaseModel):
    model_config = ConfigDict(frozen=True)

    tutor_student_id: TutorStudentId
    currency: str
    charged: Decimal = Decimal(0)
    paid: Decimal = Decimal(0)
    last_charged_on: date | None = None
    last_paid_on: date | None = None

    @property
    def balance(self) -> Decimal:
        return self.paid - self.charged
