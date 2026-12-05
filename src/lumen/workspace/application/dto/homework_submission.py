from pydantic import BaseModel, ConfigDict, Field

from lumen.core.storage import FileStorage
from lumen.shared.domain.ids import HomeworkId, HomeworkSubmissionId, TutorStudentId, UserId
from lumen.shared.domain.value_objects import Email
from lumen.workspace.application.dto.homework_attachment import uploaded_object
from lumen.workspace.domain.entities import HomeworkSubmission, SubmissionAttachment
from lumen.workspace.domain.entities.attachment import MAX_URL_LENGTH
from lumen.workspace.domain.entities.homework_submission import MAX_GRADE, MIN_GRADE
from lumen.workspace.domain.enums import AttachmentKind

MAX_ANSWER_LENGTH = 10000
MAX_FEEDBACK_LENGTH = 10000


def submission_prefix(homework_id: HomeworkId, submission_id: HomeworkSubmissionId) -> str:
    return f"homeworks/{homework_id}/submissions/{submission_id}"


class AddSubmissionFileCommand(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    kind: AttachmentKind = AttachmentKind.FILE
    key: str = Field(min_length=1, max_length=512)
    file_name: str = Field(min_length=1, max_length=255)

    async def prepare(
        self, submission: HomeworkSubmission, storage: FileStorage
    ) -> SubmissionAttachment:
        stored = await uploaded_object(
            self.key, submission_prefix(submission.homework_id, submission.id), storage
        )
        return SubmissionAttachment(
            submission_id=submission.id,
            kind=self.kind,
            name=self.file_name,
            s3_object_key=self.key,
            mime_type=stored.content_type,
            file_size_bytes=stored.size_bytes,
        )


class AddSubmissionLinkCommand(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    kind: AttachmentKind = AttachmentKind.LINK
    url: str = Field(min_length=1, max_length=MAX_URL_LENGTH)
    name: str | None = Field(default=None, min_length=1, max_length=255)

    async def prepare(
        self, submission: HomeworkSubmission, storage: FileStorage
    ) -> SubmissionAttachment:
        return SubmissionAttachment(
            submission_id=submission.id, kind=self.kind, url=self.url, name=self.name
        )


type AddSubmissionAttachmentCommand = AddSubmissionFileCommand | AddSubmissionLinkCommand


class SubmitHomeworkCommand(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    answer: str | None = Field(default=None, max_length=MAX_ANSWER_LENGTH)


class SubmissionView(BaseModel):
    submission: HomeworkSubmission
    attachments: list[SubmissionAttachment]


class GradeSubmissionCommand(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    grade: int = Field(ge=MIN_GRADE, le=MAX_GRADE)
    feedback: str | None = Field(default=None, max_length=MAX_FEEDBACK_LENGTH)


class HomeworkSubmissionEntry(BaseModel):
    tutor_student_id: TutorStudentId
    student_id: UserId
    full_name: str
    email: Email
    submission: HomeworkSubmission | None
