from abc import abstractmethod
from typing import Protocol

from lumen.shared.domain.ids import TutorStudentId, UserId
from lumen.student.domain.entities import TutorStudent
from lumen.student.domain.enums import StudentStatus


class TutorStudentRepository(Protocol):
    @abstractmethod
    async def create(self, tutor_student: TutorStudent) -> None: ...

    @abstractmethod
    async def update(self, tutor_student: TutorStudent) -> None: ...

    @abstractmethod
    async def get_by_id(self, tutor_student_id: TutorStudentId) -> TutorStudent | None: ...

    @abstractmethod
    async def get_by_ids(self, tutor_student_ids: list[TutorStudentId]) -> list[TutorStudent]: ...

    @abstractmethod
    async def exists(self, *, tutor_id: UserId, student_id: UserId) -> bool: ...

    @abstractmethod
    async def list_by_tutor(
        self, tutor_id: UserId, status: StudentStatus | None, limit: int, offset: int
    ) -> list[TutorStudent]: ...

    @abstractmethod
    async def count_by_tutor(self, tutor_id: UserId, status: StudentStatus | None) -> int: ...

    @abstractmethod
    async def list_ids_by_student(
        self, student_id: UserId, status: StudentStatus | None
    ) -> list[TutorStudentId]: ...
