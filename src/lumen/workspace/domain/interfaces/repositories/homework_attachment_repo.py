from abc import abstractmethod
from typing import Protocol

from lumen.shared.domain.ids import HomeworkAttachmentId, HomeworkId, MaterialId
from lumen.workspace.domain.entities import HomeworkAttachment, HomeworkMaterial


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
