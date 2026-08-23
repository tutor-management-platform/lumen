from datetime import datetime
from typing import Self

from pydantic import Field

from lumen.core.schemas.base import BaseSchema, UtcTimestamp
from lumen.homework.domain.entities.homework import Homework
from lumen.homework.domain.enums import HomeworkStatus
from lumen.shared.domain.ids import HomeworkId, TutorStudentId


class CreateHomeworkRequest(BaseSchema):
    tutor_student_id: TutorStudentId
    title: str = Field(max_length=255)
    description: str = Field(max_length=10000)
    due_date: UtcTimestamp | None = None
    status: HomeworkStatus = HomeworkStatus.TODO


class UpdateHomeworkRequest(BaseSchema):
    title: str | None = Field(default=None, max_length=255)
    description: str | None = Field(default=None, max_length=10000)
    due_date: UtcTimestamp | None = None
    status: HomeworkStatus | None = None


class HomeworkResponse(BaseSchema):
    id: HomeworkId
    tutor_student_id: TutorStudentId
    student_name: str | None
    title: str
    description: str
    due_date: UtcTimestamp | None
    status: HomeworkStatus
    created_at: UtcTimestamp
    updated_at: UtcTimestamp

    @classmethod
    def of(cls, item: Homework) -> Self:
        return cls(
            id=item.id,
            tutor_student_id=item.tutor_student_id,
            student_name=item.student_name,
            title=item.title,
            description=item.description,
            due_date=item.due_date,
            status=item.status,
            created_at=item.created_at,
            updated_at=item.updated_at,
        )
