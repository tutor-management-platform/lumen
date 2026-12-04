from typing import Any

from lumen.core.db.mapper import BaseMapper
from lumen.scheduling.domain.entities import LessonAttendance
from lumen.scheduling.infrastructure.db.models import LessonAttendanceModel


class LessonAttendanceMapper(BaseMapper[LessonAttendance, LessonAttendanceModel]):
    def __init__(self) -> None:
        super().__init__(LessonAttendance, LessonAttendanceModel)

    def to_dict(self, entity: LessonAttendance) -> dict[str, Any]:
        return super().to_dict(entity) | {"status": entity.status.value}


lesson_attendance_mapper = LessonAttendanceMapper()
