from abc import abstractmethod
from typing import Protocol

from lumen.shared.domain.ids import StudentId, TutorId, TutorStudentId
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
    async def exists(self, tutor_id: TutorId, student_id: StudentId) -> bool: ...

    @abstractmethod
    async def list_by_tutor(
        self, tutor_id: TutorId, status: StudentStatus | None, limit: int, offset: int
    ) -> list[TutorStudent]: ...

    @abstractmethod
    async def count_by_tutor(self, tutor_id: TutorId, status: StudentStatus | None) -> int: ...
