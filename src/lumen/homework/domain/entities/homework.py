from datetime import datetime
from uuid import uuid4

from pydantic import ConfigDict, Field

from lumen.core.errors import InvalidStateError
from lumen.homework.domain.enums import HomeworkStatus
from lumen.shared.domain.ids import HomeworkId, TutorStudentId
from lumen.shared.domain.mixins import TimestampMixin, utcnow


class Homework(TimestampMixin):
    model_config = ConfigDict(from_attributes=True)

    id: HomeworkId = Field(default_factory=lambda: HomeworkId(uuid4()))
    tutor_student_id: TutorStudentId
    title: str = Field(max_length=255)
    description: str = Field(max_length=10000)
    due_date: datetime | None = None
    status: HomeworkStatus = HomeworkStatus.TODO

    # Resolved field (not stored in the homework table directly)
    student_name: str | None = None

    def update(self, title: str | None, description: str | None, due_date: datetime | None, status: HomeworkStatus | None) -> None:
        if title is not None:
            self.title = title
        if description is not None:
            self.description = description
        if due_date is not None:
            self.due_date = due_date
        if status is not None:
            self.status = status
        self.updated_at = utcnow()

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Homework):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)
