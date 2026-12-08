from abc import abstractmethod
from typing import Protocol

from lumen.shared.domain.ids import TutorStudentId, UserId, WorkspaceId
from lumen.workspace.domain.entities import WorkspaceMembership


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
    async def find_active_among(
        self, workspace_id: WorkspaceId, tutor_student_ids: list[TutorStudentId]
    ) -> WorkspaceMembership | None: ...

    @abstractmethod
    async def list_active(self, workspace_id: WorkspaceId) -> list[WorkspaceMembership]: ...

    @abstractmethod
    async def list_by_tutor(self, tutor_id: UserId) -> list[WorkspaceMembership]: ...
