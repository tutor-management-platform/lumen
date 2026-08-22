from typing import Any
from lumen.homework.domain.entities.homework import Homework
from lumen.homework.domain.enums import HomeworkStatus
from lumen.homework.infrastructure.db.models.homework import HomeworkModel
from lumen.shared.domain.ids import HomeworkId, TutorStudentId


def to_domain(model: HomeworkModel, student_name: str | None = None) -> Homework:
    return Homework(
        id=HomeworkId(model.id),
        tutor_student_id=TutorStudentId(model.tutor_student_id),
        title=model.title,
        description=model.description,
        due_date=model.due_date,
        status=HomeworkStatus(model.status),
        created_at=model.created_at,
        updated_at=model.updated_at,
        student_name=student_name,
    )


def to_model(domain: Homework) -> dict[str, Any]:
    return {
        "id": domain.id,
        "tutor_student_id": domain.tutor_student_id,
        "title": domain.title,
        "description": domain.description,
        "due_date": domain.due_date,
        "status": domain.status.value,
        "created_at": domain.created_at,
        "updated_at": domain.updated_at,
    }
