from datetime import datetime

from pydantic import BaseModel, Field

from lumen.homework.domain.enums import HomeworkStatus
from lumen.shared.domain.ids import TutorStudentId


class CreateHomeworkCommand(BaseModel):
    tutor_student_id: TutorStudentId
    title: str = Field(max_length=255)
    description: str = Field(max_length=10000)
    due_date: datetime | None = None
    status: HomeworkStatus = HomeworkStatus.TODO


class UpdateHomeworkCommand(BaseModel):
    title: str | None = Field(default=None, max_length=255)
    description: str | None = Field(default=None, max_length=10000)
    due_date: datetime | None = None
    status: HomeworkStatus | None = None
