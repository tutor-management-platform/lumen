from pydantic import BaseModel, ConfigDict, Field

from lumen.identity.application.dto.user import UserSummary
from lumen.shared.domain.value_objects import Money
from lumen.student.domain.entities import MAX_NOTES_LENGTH, TutorStudent


class UpdateStudentCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    notes: str | None = Field(default=None, max_length=MAX_NOTES_LENGTH)
    custom_lesson_price: Money | None = None


class StudentEntry(BaseModel):
    entry: TutorStudent
    student: UserSummary
