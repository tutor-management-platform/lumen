from abc import abstractmethod
from typing import Protocol

from lumen.shared.domain.ids import StudentId, WorkspaceId
from lumen.workspace.domain.entities import WorkspaceMembership


class WorkspaceMembershipRepository(Protocol):
    @abstractmethod
    async def create(self, membership: WorkspaceMembership) -> None: ...

    @abstractmethod
    async def exists(self, workspace_id: WorkspaceId, student_id: StudentId) -> bool: ...

    @abstractmethod
    async def list_by_workspace(self, workspace_id: WorkspaceId) -> list[WorkspaceMembership]: ...

    @abstractmethod
    async def delete(self, workspace_id: WorkspaceId, student_id: StudentId) -> None: ...
