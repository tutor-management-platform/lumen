from abc import abstractmethod
from typing import Protocol

from lumen.scheduling.domain.entities import LessonAttendance
from lumen.shared.domain.ids import LessonId, TutorStudentId, UserId


class LessonAttendanceRepository(Protocol):
    @abstractmethod
    async def save(self, attendance: LessonAttendance) -> None: ...

    @abstractmethod
    async def delete(self, lesson_id: LessonId, tutor_student_id: TutorStudentId) -> None: ...

    @abstractmethod
    async def list_by_lesson(self, lesson_id: LessonId) -> list[LessonAttendance]: ...

    @abstractmethod
    async def list_uncharged_by_tutor(self, tutor_id: UserId) -> list[LessonAttendance]: ...
