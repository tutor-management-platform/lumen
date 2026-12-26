from pydantic import AwareDatetime, ConfigDict, Field
from uuid6 import uuid7

from lumen.shared.domain.enums import CaseInsensitiveStrEnum
from lumen.shared.domain.ids import (
    HomeworkId,
    HomeworkSubmissionId,
    SubmissionAttachmentId,
    TutorStudentId,
)
from lumen.shared.domain.mixins import TimestampMixin, utcnow
from lumen.shared.errors import InvalidStateError
from lumen.workspace.domain.attachment import Attachment

MIN_GRADE = 1
MAX_GRADE = 10


class SubmissionStatus(CaseInsensitiveStrEnum):
    DRAFT = "DRAFT"
    SUBMITTED_ON_TIME = "SUBMITTED_ON_TIME"
    SUBMITTED_LATE = "SUBMITTED_LATE"
    REVIEWED = "REVIEWED"


class HomeworkSubmission(TimestampMixin):
    model_config = ConfigDict(from_attributes=True)

    id: HomeworkSubmissionId = Field(default_factory=lambda: HomeworkSubmissionId(uuid7()))
    homework_id: HomeworkId
    tutor_student_id: TutorStudentId
    answer: str | None = None
    status: SubmissionStatus = SubmissionStatus.DRAFT
    submitted_at: AwareDatetime | None = None
    grade: int | None = Field(default=None, ge=MIN_GRADE, le=MAX_GRADE)
    feedback: str | None = None
    feedback_at: AwareDatetime | None = None

    @property
    def is_reviewed(self) -> bool:
        return self.status is SubmissionStatus.REVIEWED

    def ensure_editable(self) -> None:
        if self.is_reviewed:
            raise InvalidStateError("A reviewed submission can no longer change")

    def revise(self) -> None:
        self.ensure_editable()
        self.status = SubmissionStatus.DRAFT
        self.submitted_at = None
        self.updated_at = utcnow()

    def submit(self, answer: str | None, due_date: AwareDatetime | None, at: AwareDatetime) -> None:
        late = due_date is not None and at > due_date
        self.answer = answer
        self.status = (
            SubmissionStatus.SUBMITTED_LATE if late else SubmissionStatus.SUBMITTED_ON_TIME
        )
        self.submitted_at = at
        self.updated_at = at

    def review(self, grade: int, feedback: str | None, at: AwareDatetime) -> None:
        if self.status is SubmissionStatus.DRAFT:
            raise InvalidStateError("A draft cannot be graded")
        self.grade = grade
        self.feedback = feedback
        self.feedback_at = at
        self.status = SubmissionStatus.REVIEWED
        self.updated_at = at


class SubmissionAttachment(Attachment):
    id: SubmissionAttachmentId = Field(default_factory=lambda: SubmissionAttachmentId(uuid7()))
    submission_id: HomeworkSubmissionId
    created_at: AwareDatetime = Field(default_factory=utcnow)
