from pydantic import AwareDatetime, ConfigDict, Field
from uuid6 import uuid7

from lumen.core.errors import InvalidStateError
from lumen.shared.domain.ids import (
    HomeworkId,
    HomeworkSubmissionId,
    SubmissionAttachmentId,
    WorkspaceMembershipId,
)
from lumen.shared.domain.mixins import TimestampMixin, utcnow
from lumen.workspace.domain.entities.attachment import Attachment
from lumen.workspace.domain.enums import SubmissionStatus


class HomeworkSubmission(TimestampMixin):
    model_config = ConfigDict(from_attributes=True)

    id: HomeworkSubmissionId = Field(default_factory=lambda: HomeworkSubmissionId(uuid7()))
    homework_id: HomeworkId
    workspace_student_id: WorkspaceMembershipId
    answer: str | None = None
    status: SubmissionStatus = SubmissionStatus.DRAFT
    submitted_at: AwareDatetime | None = None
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


class SubmissionAttachment(Attachment):
    id: SubmissionAttachmentId = Field(default_factory=lambda: SubmissionAttachmentId(uuid7()))
    submission_id: HomeworkSubmissionId
    created_at: AwareDatetime = Field(default_factory=utcnow)
