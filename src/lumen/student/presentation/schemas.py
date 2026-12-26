from decimal import Decimal
from typing import Self

from pydantic import Field, model_validator

from lumen.core.schemas.base import BaseSchema, UtcTimestamp
from lumen.shared.domain.ids import StudentInvitationId, TutorStudentId, UserId
from lumen.shared.domain.value_objects import CurrencyCode, Email, Money, MoneyAmount
from lumen.student.application.invitations import InvitationPreview, InviteStudentCommand
from lumen.student.application.students import StudentEntry, UpdateStudentCommand
from lumen.student.domain.invitation import InvitationStatus, StudentInvitation
from lumen.student.domain.student import MAX_NOTES_LENGTH, StudentStatus


class UpdateStudentRequest(BaseSchema):
    notes: str | None = Field(default=None, max_length=MAX_NOTES_LENGTH)
    custom_lesson_price: MoneyAmount | None = None
    currency: CurrencyCode | None = None

    @model_validator(mode="after")
    def _check_price_is_complete(self) -> Self:
        half_sent = len({"custom_lesson_price", "currency"} & self.model_fields_set) == 1
        if half_sent or (self.custom_lesson_price is None) != (self.currency is None):
            raise ValueError("customLessonPrice and currency must be given together")
        return self

    def to_command(self) -> UpdateStudentCommand:
        changes = self.model_dump(exclude_unset=True, exclude={"custom_lesson_price", "currency"})
        if "custom_lesson_price" in self.model_fields_set:
            changes["custom_lesson_price"] = Money.of(self.custom_lesson_price, self.currency)
        return UpdateStudentCommand(**changes)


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


class InviteStudentRequest(BaseSchema):
    email: Email

    def to_command(self) -> InviteStudentCommand:
        return InviteStudentCommand(email=self.email)


class InvitationResponse(BaseSchema):
    id: StudentInvitationId
    email: Email
    status: InvitationStatus
    expired: bool
    expires_at: UtcTimestamp
    last_sent_at: UtcTimestamp | None
    send_failed_at: UtcTimestamp | None
    created_at: UtcTimestamp

    @classmethod
    def of(cls, invitation: StudentInvitation) -> Self:
        return cls(
            id=invitation.id,
            email=invitation.email,
            status=invitation.status,
            expired=invitation.is_expired,
            expires_at=invitation.expires_at,
            last_sent_at=invitation.last_sent_at,
            send_failed_at=invitation.send_failed_at,
            created_at=invitation.created_at,
        )


class InvitationPreviewResponse(BaseSchema):
    tutor_name: str
    tutor_photo_url: str | None
    email: Email
    status: InvitationStatus
    expired: bool
    expires_at: UtcTimestamp

    @classmethod
    def of(cls, preview: InvitationPreview) -> Self:
        invitation = preview.invitation
        return cls(
            tutor_name=preview.tutor.full_name,
            tutor_photo_url=preview.tutor.photo_url,
            email=invitation.email,
            status=invitation.status,
            expired=invitation.is_expired,
            expires_at=invitation.expires_at,
        )
