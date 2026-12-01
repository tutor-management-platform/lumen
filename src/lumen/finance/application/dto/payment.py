from datetime import date

from pydantic import BaseModel, ConfigDict, Field

from lumen.finance.domain.entities import MAX_NOTE_LENGTH
from lumen.finance.domain.enums import PaymentMethod
from lumen.shared.domain.ids import TutorStudentId
from lumen.shared.domain.value_objects import Money


class RecordPaymentCommand(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    tutor_student_id: TutorStudentId
    amount: Money
    method: PaymentMethod
    paid_on: date
    note: str | None = Field(default=None, max_length=MAX_NOTE_LENGTH)
