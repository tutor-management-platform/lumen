from datetime import date
from enum import StrEnum

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator
from uuid6 import uuid7

from lumen.shared.domain.ids import PaymentId, TutorStudentId, UserId
from lumen.shared.domain.mixins import utcnow
from lumen.shared.domain.value_objects import Money

MAX_NOTE_LENGTH = 1000


class PaymentMethod(StrEnum):
    CASH = "CASH"
    CARD = "CARD"
    BANK_TRANSFER = "BANK_TRANSFER"


class Payment(BaseModel):
    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)

    id: PaymentId = Field(default_factory=lambda: PaymentId(uuid7()))
    tutor_id: UserId
    tutor_student_id: TutorStudentId
    amount: Money
    method: PaymentMethod
    paid_on: date
    note: str | None = Field(default=None, max_length=MAX_NOTE_LENGTH)
    created_at: AwareDatetime = Field(default_factory=utcnow)

    @field_validator("amount")
    @classmethod
    def _check_amount_is_positive(cls, value: Money) -> Money:
        if value.amount <= 0:
            raise ValueError("Payment amount must be positive")
        return value

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Payment):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)


class PaymentFilter(BaseModel):
    model_config = ConfigDict(frozen=True)

    tutor_student_id: TutorStudentId | None = None
    start: date | None = None
    end: date | None = None
    method: PaymentMethod | None = None
