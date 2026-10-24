from abc import abstractmethod
from typing import Protocol

from lumen.shared.domain.ids import TutorStudentId, UserId, WorkspaceId
from lumen.workspace.domain.entities import WorkspaceMembership


class WorkspaceMembershipRepository(Protocol):
    @abstractmethod
    async def create(self, membership: WorkspaceMembership) -> None: ...

    @abstractmethod
    async def exists(self, workspace_id: WorkspaceId, tutor_student_id: TutorStudentId) -> bool: ...

    @abstractmethod
    async def find_for_student(
        self, workspace_id: WorkspaceId, student_id: UserId
    ) -> WorkspaceMembership | None: ...

    @abstractmethod
    async def list_by_workspace(self, workspace_id: WorkspaceId) -> list[WorkspaceMembership]: ...

    @abstractmethod
    async def delete(self, workspace_id: WorkspaceId, tutor_student_id: TutorStudentId) -> None: ...
