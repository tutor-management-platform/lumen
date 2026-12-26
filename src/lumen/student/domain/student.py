from pydantic import ConfigDict, Field
from uuid6 import uuid7

from lumen.core.errors import InvalidStateError
from lumen.shared.domain.enums import CaseInsensitiveStrEnum
from lumen.shared.domain.ids import TutorStudentId, UserId
from lumen.shared.domain.mixins import TimestampMixin, VersionMixin, utcnow
from lumen.shared.domain.value_objects import Money

MAX_NOTES_LENGTH = 10_000


class StudentStatus(CaseInsensitiveStrEnum):
    ACTIVE = "ACTIVE"
    ARCHIVED = "ARCHIVED"


class TutorStudent(TimestampMixin, VersionMixin):
    model_config = ConfigDict(from_attributes=True)

    id: TutorStudentId = Field(default_factory=lambda: TutorStudentId(uuid7()))
    tutor_id: UserId
    student_id: UserId
    notes: str | None = Field(default=None, max_length=MAX_NOTES_LENGTH)
    custom_lesson_price: Money | None = None
    status: StudentStatus = StudentStatus.ACTIVE

    @property
    def is_active(self) -> bool:
        return self.status is StudentStatus.ACTIVE

    def update(self, notes: str | None, custom_lesson_price: Money | None) -> None:
        self.notes = notes
        self.custom_lesson_price = custom_lesson_price
        self.updated_at = utcnow()

    def archive(self) -> None:
        if self.status is StudentStatus.ARCHIVED:
            raise InvalidStateError("Student is already archived")
        self.status = StudentStatus.ARCHIVED
        self.updated_at = utcnow()

    def activate(self) -> None:
        if self.status is StudentStatus.ACTIVE:
            raise InvalidStateError("Student is already active")
        self.status = StudentStatus.ACTIVE
        self.updated_at = utcnow()

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, TutorStudent):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)
