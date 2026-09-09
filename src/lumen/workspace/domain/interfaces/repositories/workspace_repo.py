from abc import abstractmethod
from typing import Protocol

from lumen.shared.domain.ids import UserId, WorkspaceId
from lumen.workspace.domain.entities import Workspace
from lumen.workspace.domain.enums import WorkspaceStatus


class WorkspaceRepository(Protocol):
    @abstractmethod
    async def create(self, workspace: Workspace) -> None: ...

    @abstractmethod
    async def update(self, workspace: Workspace) -> None: ...

    @abstractmethod
    async def get_by_id(self, workspace_id: WorkspaceId) -> Workspace | None: ...

    @abstractmethod
    async def list_by_tutor(
        self, tutor_id: UserId, status: WorkspaceStatus | None, limit: int, offset: int
    ) -> list[Workspace]: ...

    @abstractmethod
    async def get_workspace_ids_by_tutor(self, tutor_id: UserId) -> list[WorkspaceId]: ...

    @abstractmethod
    async def count_by_tutor(self, tutor_id: UserId, status: WorkspaceStatus | None) -> int: ...

    @abstractmethod
    async def list_by_student(self, student_id: UserId) -> list[Workspace]: ...

    @abstractmethod
    async def get_workspace_ids_by_student(self, student_id: UserId) -> list[WorkspaceId]: ...
