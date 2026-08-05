from uuid import uuid4

from pydantic import ConfigDict, Field

from lumen.core.errors import InvalidStateError
from lumen.shared.domain.ids import StudentId, TutorId, TutorStudentId
from lumen.shared.domain.mixins import TimestampMixin, utcnow
from lumen.shared.domain.value_objects import Money
from lumen.student.domain.enums import StudentStatus

MAX_NOTES_LENGTH = 10_000


class TutorStudent(TimestampMixin):
    model_config = ConfigDict(from_attributes=True)

    id: TutorStudentId = Field(default_factory=lambda: TutorStudentId(uuid4()))
    tutor_id: TutorId
    student_id: StudentId
    notes: str | None = Field(default=None, max_length=MAX_NOTES_LENGTH)
    custom_price: Money | None = None
    status: StudentStatus = StudentStatus.ACTIVE

    @property
    def is_active(self) -> bool:
        return self.status is StudentStatus.ACTIVE

    def update(self, notes: str | None, custom_price: Money | None) -> None:
        self.notes = notes
        self.custom_price = custom_price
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
