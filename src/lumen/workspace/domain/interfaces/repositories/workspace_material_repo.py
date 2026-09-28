from abc import abstractmethod
from typing import Protocol

from lumen.shared.domain.ids import MaterialId, WorkspaceId
from lumen.workspace.domain.entities import WorkspaceMaterial


class WorkspaceMaterialRepository(Protocol):
    @abstractmethod
    async def create(self, attachment: WorkspaceMaterial) -> None: ...

    @abstractmethod
    async def exists(self, workspace_id: WorkspaceId, material_id: MaterialId) -> bool: ...

    @abstractmethod
    async def list_by_workspace(
        self, workspace_id: WorkspaceId, limit: int, offset: int
    ) -> list[WorkspaceMaterial]: ...

    @abstractmethod
    async def count_by_workspace(self, workspace_id: WorkspaceId) -> int: ...

    @abstractmethod
    async def delete(self, workspace_id: WorkspaceId, material_id: MaterialId) -> None: ...
