from abc import ABC, abstractmethod

from lumen.core.schemas.pagination import PageRequest, PageResponse
from lumen.homework.domain.entities.homework import Homework
from lumen.homework.domain.enums import HomeworkStatus
from lumen.shared.domain.ids import HomeworkId, TutorStudentId, UserId


class HomeworkRepository(ABC):
    @abstractmethod
    async def get_by_id(self, tutor_id: UserId, homework_id: HomeworkId) -> Homework | None:
        """Get a homework by its ID, ensuring it belongs to a student of the given tutor."""

    @abstractmethod
    async def get_all(
        self, tutor_id: UserId, status: HomeworkStatus | None, page: PageRequest
    ) -> PageResponse[Homework]:
        """Get all homeworks for the tutor's students, paginated and optionally filtered by status."""
    @abstractmethod
    async def get_all_for_student(
        self, student_id: UserId, status: HomeworkStatus | None, page: PageRequest
    ) -> PageResponse[Homework]:
        """Get all homeworks assigned to a student, paginated and optionally filtered by status."""

    @abstractmethod
    async def save(self, homework: Homework) -> None:
        """Save a new homework."""

    @abstractmethod
    async def update(self, homework: Homework) -> None:
        """Update an existing homework."""

    @abstractmethod
    async def delete(self, homework_id: HomeworkId) -> None:
        """Delete a homework."""
