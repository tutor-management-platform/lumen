from enum import StrEnum

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from lumen.shared.domain.ids import LessonId, TutorStudentId
from lumen.shared.domain.mixins import utcnow


class LessonAbsence(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    lesson_id: LessonId
    tutor_student_id: TutorStudentId
    chargeable: bool
    notified: bool
    created_at: AwareDatetime = Field(default_factory=utcnow)


class AttendanceStatus(StrEnum):
    ATTENDED = "ATTENDED"
    ABSENT = "ABSENT"
