from abc import abstractmethod
from typing import Protocol

from lumen.shared.domain.ids import (
    HomeworkId,
    HomeworkSubmissionId,
    SubmissionAttachmentId,
    TutorStudentId,
    WorkspaceId,
)
from lumen.workspace.domain.entities import HomeworkSubmission, SubmissionAttachment


class HomeworkSubmissionRepository(Protocol):
    @abstractmethod
    async def create_or_get(self, submission: HomeworkSubmission) -> HomeworkSubmission: ...

    @abstractmethod
    async def update(self, submission: HomeworkSubmission) -> None: ...

    @abstractmethod
    async def get(
        self, homework_id: HomeworkId, tutor_student_id: TutorStudentId
    ) -> HomeworkSubmission | None: ...

    @abstractmethod
    async def get_submitted(
        self, homework_id: HomeworkId, submission_id: HomeworkSubmissionId
    ) -> HomeworkSubmission | None: ...

    @abstractmethod
    async def list_submitted(self, homework_id: HomeworkId) -> list[HomeworkSubmission]: ...

    @abstractmethod
    async def add_attachment(self, attachment: SubmissionAttachment) -> None: ...

    @abstractmethod
    async def get_attachment(
        self, submission_id: HomeworkSubmissionId, attachment_id: SubmissionAttachmentId
    ) -> SubmissionAttachment | None: ...

    @abstractmethod
    async def list_attachments(
        self, submission_id: HomeworkSubmissionId
    ) -> list[SubmissionAttachment]: ...

    @abstractmethod
    async def delete_attachment(self, attachment_id: SubmissionAttachmentId) -> None: ...

    @abstractmethod
    async def has_work(
        self, workspace_id: WorkspaceId, tutor_student_id: TutorStudentId
    ) -> bool: ...
