from datetime import date

from pydantic import BaseModel, ConfigDict

from lumen.finance.domain.enums import PaymentMethod
from lumen.shared.domain.ids import TutorStudentId


class PaymentFilter(BaseModel):
    model_config = ConfigDict(frozen=True)

    tutor_student_id: TutorStudentId | None = None
    start: date | None = None
    end: date | None = None
    method: PaymentMethod | None = None
