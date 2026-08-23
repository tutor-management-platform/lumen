from decimal import Decimal
from typing import Self

from pydantic import Field, model_validator

from lumen.core.schemas.base import BaseSchema, UtcTimestamp
from lumen.shared.domain.ids import TutorStudentId, UserId
from lumen.shared.domain.value_objects import CurrencyCode, Email, Money, MoneyAmount
from lumen.student.application.dto import StudentEntry, UpdateStudentCommand
from lumen.student.domain.entities import MAX_NOTES_LENGTH
from lumen.student.domain.enums import StudentStatus


class AddStudentRequest(BaseSchema):
    student_id: UserId | None = None
    email: Email | None = None


class UpdateStudentRequest(BaseSchema):
    notes: str | None = Field(default=None, max_length=MAX_NOTES_LENGTH)
    custom_lesson_price: MoneyAmount | None = None
    currency: CurrencyCode | None = None

    @model_validator(mode="after")
    def _check_price_is_complete(self) -> Self:
        if (self.custom_lesson_price is None) != (self.currency is None):
            raise ValueError("customLessonPrice and currency must be given together")
        return self

    def to_command(self) -> UpdateStudentCommand:
        return UpdateStudentCommand(
            notes=self.notes, custom_lesson_price=Money.of(self.custom_lesson_price, self.currency)
        )


class StudentResponse(BaseSchema):
    id: TutorStudentId
    student_id: UserId
    full_name: str
    email: Email
    photo_url: str | None
    notes: str | None
    custom_lesson_price: Decimal | None
    currency: str | None
    status: StudentStatus
    created_at: UtcTimestamp
    updated_at: UtcTimestamp

    @classmethod
    def of(cls, item: StudentEntry) -> Self:
        entry, student = item.entry, item.student
        price = entry.custom_lesson_price
        return cls(
            id=entry.id,
            student_id=entry.student_id,
            full_name=student.full_name,
            email=student.email,
            photo_url=student.photo_url,
            notes=entry.notes,
            custom_lesson_price=price.amount if price else None,
            currency=price.currency if price else None,
            status=entry.status,
            created_at=entry.created_at,
            updated_at=entry.updated_at,
        )
