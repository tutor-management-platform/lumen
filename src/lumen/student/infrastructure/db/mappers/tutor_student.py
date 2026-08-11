from typing import Any

from lumen.core.db.mapper import BaseMapper
from lumen.shared.domain.value_objects import Money
from lumen.student.domain.entities import TutorStudent
from lumen.student.domain.enums import StudentStatus
from lumen.student.infrastructure.db.models import TutorStudentModel


class TutorStudentMapper(BaseMapper[TutorStudent, TutorStudentModel]):
    def __init__(self) -> None:
        super().__init__(TutorStudent, TutorStudentModel)

    def to_domain(self, model: TutorStudentModel) -> TutorStudent:
        return TutorStudent(
            id=model.id,
            tutor_id=model.tutor_id,
            student_id=model.student_id,
            notes=model.notes,
            custom_lesson_price=Money.of(model.custom_lesson_price, model.currency),
            status=StudentStatus(model.status),
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    def to_dict(self, entity: TutorStudent) -> dict[str, Any]:
        price = entity.custom_lesson_price
        return super().to_dict(entity) | {
            "custom_lesson_price": price.amount if price else None,
            "currency": price.currency if price else None,
            "status": entity.status.value,
        }


tutor_student_mapper = TutorStudentMapper()
