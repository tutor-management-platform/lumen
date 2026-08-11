from pydantic import BaseModel, ConfigDict, Field

from lumen.identity.application.dto.user import UserSummary
from lumen.shared.domain.ids import UserId
from lumen.shared.domain.value_objects import Email, Money
from lumen.student.domain.entities import MAX_NOTES_LENGTH, TutorStudent


class AddStudentCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    student_id: UserId | None = None
    email: Email | None = None


class UpdateStudentCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    notes: str | None = Field(default=None, max_length=MAX_NOTES_LENGTH)
    custom_lesson_price: Money | None = None


class StudentEntry(BaseModel):
    entry: TutorStudent
    student: UserSummary
