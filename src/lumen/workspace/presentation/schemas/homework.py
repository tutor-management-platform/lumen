from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import MISSING, ConfigDict, Field

from lumen.core.schemas.base import BaseSchema, RequestTimestamp, UtcTimestamp
from lumen.shared.domain.ids import (
    HomeworkId,
    HomeworkSubmissionId,
    MaterialId,
    SubmissionAttachmentId,
    TutorStudentId,
    UserId,
    WorkspaceId,
)
from lumen.shared.domain.value_objects import Email
from lumen.workspace.application.attachments import (
    AttachFileCommand,
    AttachLinkCommand,
    ReserveUploadCommand,
)
from lumen.workspace.application.submissions import (
    MAX_ANSWER_LENGTH,
    MAX_FEEDBACK_LENGTH,
    AddSubmissionFileCommand,
    AddSubmissionLinkCommand,
    GradeSubmissionCommand,
    HomeworkSubmissionEntry,
    SubmissionView,
    SubmitHomeworkCommand,
)
from lumen.workspace.domain.attachment import AttachmentKind, AttachmentSource, LinkUrl
from lumen.workspace.domain.homework import Homework, HomeworkStatus
from lumen.workspace.domain.submission import (
    MAX_GRADE,
    MIN_GRADE,
    HomeworkSubmission,
    SubmissionAttachment,
    SubmissionStatus,
)


class CreateHomeworkRequest(BaseSchema):
    model_config = ConfigDict(str_strip_whitespace=True)

    workspace_id: WorkspaceId
    title: str = Field(min_length=1, max_length=255)
    description: str = Field(max_length=10000)
    due_date: RequestTimestamp | None = None
    status: HomeworkStatus = HomeworkStatus.TODO


class UpdateHomeworkRequest(BaseSchema):
    model_config = ConfigDict(str_strip_whitespace=True)

    title: str | MISSING = Field(default=MISSING, min_length=1, max_length=255)
    description: str | MISSING = Field(default=MISSING, max_length=10000)
    due_date: RequestTimestamp | MISSING | None = MISSING
    status: HomeworkStatus | MISSING = MISSING


class HomeworkResponse(BaseSchema):
    id: HomeworkId
    workspace_id: WorkspaceId
    title: str
    description: str
    due_date: UtcTimestamp | None
    status: HomeworkStatus
    created_at: UtcTimestamp
    updated_at: UtcTimestamp

    @classmethod
    def of(cls, item: Homework) -> Self:
        return cls(
            id=item.id,
            workspace_id=item.workspace_id,
            title=item.title,
            description=item.description,
            due_date=item.due_date,
            status=item.status,
            created_at=item.created_at,
            updated_at=item.updated_at,
        )


class HomeworkSummaryResponse(BaseSchema):
    id: HomeworkId
    workspace_id: WorkspaceId
    title: str
    status: HomeworkStatus
    due_date: UtcTimestamp | None
    created_at: UtcTimestamp

    @classmethod
    def of(cls, item: Homework) -> Self:
        return cls(
            id=item.id,
            workspace_id=item.workspace_id,
            title=item.title,
            status=item.status,
            due_date=item.due_date,
            created_at=item.created_at,
        )


class ReserveHomeworkUploadRequest(BaseSchema):
    model_config = ConfigDict(str_strip_whitespace=True)

    file_name: str = Field(min_length=1, max_length=255)
    mime_type: str = Field(min_length=1, max_length=100)
    file_size_bytes: int = Field(gt=0)

    def to_command(self) -> ReserveUploadCommand:
        return ReserveUploadCommand(**self.model_dump())


class HomeworkUploadResponse(BaseSchema):
    key: str
    url: str
    required_headers: dict[str, str]
    expires_at: UtcTimestamp


class AttachFileRequest(BaseSchema):
    model_config = ConfigDict(str_strip_whitespace=True)

    kind: Literal["FILE"]
    key: str = Field(min_length=1, max_length=512)
    file_name: str = Field(min_length=1, max_length=255)

    def to_command(self) -> AttachFileCommand:
        return AttachFileCommand(key=self.key, file_name=self.file_name)


class AttachLinkRequest(BaseSchema):
    model_config = ConfigDict(str_strip_whitespace=True)

    kind: Literal["LINK"]
    url: LinkUrl
    name: str | None = Field(default=None, min_length=1, max_length=255)

    def to_command(self) -> AttachLinkCommand:
        return AttachLinkCommand(url=self.url, name=self.name)


AttachToHomeworkRequest = Annotated[
    AttachFileRequest | AttachLinkRequest, Field(discriminator="kind")
]


class AttachHomeworkMaterialRequest(BaseSchema):
    material_id: MaterialId


class HomeworkAttachmentResponse(BaseSchema):
    id: UUID
    kind: AttachmentKind
    source: AttachmentSource
    name: str | None
    attached_at: UtcTimestamp
    mime_type: str | None = None
    file_size_bytes: int | None = None
    url: str | None = None


class HomeworkAttachmentDownloadResponse(BaseSchema):
    url: str


class AddSubmissionFileRequest(BaseSchema):
    model_config = ConfigDict(str_strip_whitespace=True)

    kind: Literal["FILE"]
    key: str = Field(min_length=1, max_length=512)
    file_name: str = Field(min_length=1, max_length=255)

    def to_command(self) -> AddSubmissionFileCommand:
        return AddSubmissionFileCommand(key=self.key, file_name=self.file_name)


class AddSubmissionLinkRequest(BaseSchema):
    model_config = ConfigDict(str_strip_whitespace=True)

    kind: Literal["LINK"]
    url: LinkUrl
    name: str | None = Field(default=None, min_length=1, max_length=255)

    def to_command(self) -> AddSubmissionLinkCommand:
        return AddSubmissionLinkCommand(url=self.url, name=self.name)


AddSubmissionAttachmentRequest = Annotated[
    AddSubmissionFileRequest | AddSubmissionLinkRequest, Field(discriminator="kind")
]


class SubmitHomeworkRequest(BaseSchema):
    model_config = ConfigDict(str_strip_whitespace=True)

    answer: str | None = Field(default=None, max_length=MAX_ANSWER_LENGTH)

    def to_command(self) -> SubmitHomeworkCommand:
        return SubmitHomeworkCommand(answer=self.answer)


class GradeSubmissionRequest(BaseSchema):
    model_config = ConfigDict(str_strip_whitespace=True)

    grade: int = Field(ge=MIN_GRADE, le=MAX_GRADE)
    feedback: str | None = Field(default=None, max_length=MAX_FEEDBACK_LENGTH)

    def to_command(self) -> GradeSubmissionCommand:
        return GradeSubmissionCommand(grade=self.grade, feedback=self.feedback)


class SubmissionAttachmentResponse(BaseSchema):
    id: SubmissionAttachmentId
    kind: AttachmentKind
    name: str | None
    attached_at: UtcTimestamp
    mime_type: str | None = None
    file_size_bytes: int | None = None
    url: str | None = None

    @classmethod
    def of(cls, attachment: SubmissionAttachment) -> Self:
        return cls(
            id=attachment.id,
            kind=attachment.kind,
            name=attachment.name,
            attached_at=attachment.created_at,
            mime_type=attachment.mime_type,
            file_size_bytes=attachment.file_size_bytes,
            url=attachment.url,
        )


class HomeworkSubmissionResponse(BaseSchema):
    id: HomeworkSubmissionId
    homework_id: HomeworkId
    answer: str | None
    status: SubmissionStatus
    submitted_at: UtcTimestamp | None
    grade: int | None
    feedback: str | None
    feedback_at: UtcTimestamp | None
    attachments: list[SubmissionAttachmentResponse]

    @classmethod
    def of(cls, view: SubmissionView) -> Self:
        submission = view.submission
        return cls(
            id=submission.id,
            homework_id=submission.homework_id,
            answer=submission.answer,
            status=submission.status,
            submitted_at=submission.submitted_at,
            grade=submission.grade,
            feedback=submission.feedback,
            feedback_at=submission.feedback_at,
            attachments=[SubmissionAttachmentResponse.of(item) for item in view.attachments],
        )


class SubmissionSummaryResponse(BaseSchema):
    id: HomeworkSubmissionId
    status: SubmissionStatus
    submitted_at: UtcTimestamp | None
    grade: int | None

    @classmethod
    def of(cls, submission: HomeworkSubmission) -> Self:
        return cls(
            id=submission.id,
            status=submission.status,
            submitted_at=submission.submitted_at,
            grade=submission.grade,
        )


class HomeworkSubmissionEntryResponse(BaseSchema):
    tutor_student_id: TutorStudentId
    student_id: UserId
    full_name: str
    email: Email
    submission: SubmissionSummaryResponse | None

    @classmethod
    def of(cls, entry: HomeworkSubmissionEntry) -> Self:
        return cls(
            tutor_student_id=entry.tutor_student_id,
            student_id=entry.student_id,
            full_name=entry.full_name,
            email=entry.email,
            submission=SubmissionSummaryResponse.of(entry.submission) if entry.submission else None,
        )
