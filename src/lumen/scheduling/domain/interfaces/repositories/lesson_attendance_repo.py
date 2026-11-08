from abc import abstractmethod
from typing import Protocol

from lumen.scheduling.domain.entities import LessonAttendance
from lumen.shared.domain.ids import LessonId, TutorStudentId


class LessonAttendanceRepository(Protocol):
    @abstractmethod
    async def save(self, attendance: LessonAttendance) -> None: ...

    @abstractmethod
    async def delete(self, lesson_id: LessonId, tutor_student_id: TutorStudentId) -> None: ...

    @abstractmethod
    async def list_by_lesson(self, lesson_id: LessonId) -> list[LessonAttendance]: ...
