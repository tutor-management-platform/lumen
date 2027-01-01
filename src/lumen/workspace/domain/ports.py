from abc import ABC, abstractmethod
from typing import Protocol

from lumen.shared.domain.ids import (
    HomeworkAttachmentId,
    HomeworkId,
    HomeworkSubmissionId,
    MaterialId,
    SubmissionAttachmentId,
    TutorStudentId,
    UserId,
    WorkspaceId,
)
from lumen.shared.pagination import Page, PageRequest
from lumen.workspace.domain.attachment import HomeworkAttachment, HomeworkMaterial
from lumen.workspace.domain.homework import (
    Homework,
    HomeworkStatus,
    HomeworkToReview,
    StudentHomework,
)
from lumen.workspace.domain.submission import HomeworkSubmission, SubmissionAttachment
from lumen.workspace.domain.workspace import (
    Workspace,
    WorkspaceMaterial,
    WorkspaceMembership,
    WorkspaceStatus,
)


class WorkspaceRepository(Protocol):
    @abstractmethod
    async def create(self, workspace: Workspace) -> None: ...

    @abstractmethod
    async def update(self, workspace: Workspace) -> None: ...

    @abstractmethod
    async def delete(self, workspace_id: WorkspaceId) -> None: ...

    @abstractmethod
    async def get_for_tutor(self, tutor_id: UserId, workspace_id: WorkspaceId) -> Workspace: ...

    @abstractmethod
    async def get_for_student(
        self, tutor_student_ids: list[TutorStudentId], workspace_id: WorkspaceId
    ) -> Workspace: ...

    @abstractmethod
    async def list_for_tutor(
        self, tutor_id: UserId, status: WorkspaceStatus | None, page: PageRequest
    ) -> Page[Workspace]: ...

    @abstractmethod
    async def list_for_student(
        self,
        tutor_student_ids: list[TutorStudentId],
        status: WorkspaceStatus | None,
        page: PageRequest,
    ) -> Page[Workspace]: ...

    @abstractmethod
    async def list_names(self, tutor_id: UserId) -> dict[WorkspaceId, str]: ...


class WorkspaceMembershipRepository(Protocol):
    @abstractmethod
    async def create(self, membership: WorkspaceMembership) -> None: ...

    @abstractmethod
    async def update(self, membership: WorkspaceMembership) -> None: ...

    @abstractmethod
    async def get_active(
        self, workspace_id: WorkspaceId, tutor_student_id: TutorStudentId
    ) -> WorkspaceMembership | None: ...

    @abstractmethod
    async def list_active(self, workspace_id: WorkspaceId) -> list[WorkspaceMembership]: ...

    @abstractmethod
    async def list_by_workspace(self, workspace_id: WorkspaceId) -> list[WorkspaceMembership]: ...

    @abstractmethod
    async def list_for_tutor(self, tutor_id: UserId) -> list[WorkspaceMembership]: ...


class WorkspaceMaterialRepository(Protocol):
    @abstractmethod
    async def create(self, attachment: WorkspaceMaterial) -> None: ...

    @abstractmethod
    async def exists(self, workspace_id: WorkspaceId, material_id: MaterialId) -> bool: ...

    @abstractmethod
    async def list_by_workspace(
        self, workspace_id: WorkspaceId, page: PageRequest
    ) -> Page[WorkspaceMaterial]: ...

    @abstractmethod
    async def delete(self, workspace_id: WorkspaceId, material_id: MaterialId) -> None: ...


class HomeworkRepository(ABC):
    @abstractmethod
    async def get_for_tutor(self, tutor_id: UserId, homework_id: HomeworkId) -> Homework: ...

    @abstractmethod
    async def get_for_student(
        self, tutor_student_ids: list[TutorStudentId], homework_id: HomeworkId
    ) -> StudentHomework: ...

    @abstractmethod
    async def list_for_tutor(
        self,
        tutor_id: UserId,
        workspace_id: WorkspaceId | None,
        status: HomeworkStatus | None,
        page: PageRequest,
    ) -> Page[Homework]: ...

    @abstractmethod
    async def list_for_student(
        self,
        tutor_student_ids: list[TutorStudentId],
        workspace_id: WorkspaceId | None,
        status: HomeworkStatus | None,
        page: PageRequest,
    ) -> Page[Homework]: ...

    @abstractmethod
    async def list_to_review(self, tutor_id: UserId) -> list[HomeworkToReview]: ...

    @abstractmethod
    async def save(self, homework: Homework) -> None: ...

    @abstractmethod
    async def update(self, homework: Homework) -> None: ...

    @abstractmethod
    async def delete(self, homework_id: HomeworkId) -> None: ...

    @abstractmethod
    async def delete_all(self, workspace_id: WorkspaceId) -> list[HomeworkId]: ...

    @abstractmethod
    async def count(self, workspace_id: WorkspaceId) -> int: ...


class HomeworkAttachmentRepository(Protocol):
    @abstractmethod
    async def create(self, attachment: HomeworkAttachment) -> None: ...

    @abstractmethod
    async def get(
        self, homework_id: HomeworkId, attachment_id: HomeworkAttachmentId
    ) -> HomeworkAttachment | None: ...

    @abstractmethod
    async def list_by_homework(self, homework_id: HomeworkId) -> list[HomeworkAttachment]: ...

    @abstractmethod
    async def delete(self, attachment_id: HomeworkAttachmentId) -> None: ...


class HomeworkMaterialRepository(Protocol):
    @abstractmethod
    async def create(self, link: HomeworkMaterial) -> None: ...

    @abstractmethod
    async def exists(self, homework_id: HomeworkId, material_id: MaterialId) -> bool: ...

    @abstractmethod
    async def list_by_homework(self, homework_id: HomeworkId) -> list[HomeworkMaterial]: ...

    @abstractmethod
    async def delete(self, homework_id: HomeworkId, material_id: MaterialId) -> None: ...


class HomeworkSubmissionRepository(Protocol):
    @abstractmethod
    async def create_or_get(self, submission: HomeworkSubmission) -> HomeworkSubmission: ...

    @abstractmethod
    async def update(self, submission: HomeworkSubmission) -> None: ...

    @abstractmethod
    async def get(
        self,
        homework_id: HomeworkId,
        tutor_student_id: TutorStudentId,
        *,
        for_update: bool = False,
    ) -> HomeworkSubmission | None: ...

    @abstractmethod
    async def get_submitted(
        self,
        homework_id: HomeworkId,
        submission_id: HomeworkSubmissionId,
        *,
        for_update: bool = False,
    ) -> HomeworkSubmission | None: ...

    @abstractmethod
    async def list_submitted(self, homework_id: HomeworkId) -> list[HomeworkSubmission]: ...

    @abstractmethod
    async def count_submitted(self, workspace_id: WorkspaceId) -> int: ...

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
