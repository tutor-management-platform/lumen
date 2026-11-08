from typing import Any

from lumen.core.db.mapper import BaseMapper
from lumen.scheduling.domain.entities import Lesson, LessonStatus
from lumen.scheduling.infrastructure.db.models import LessonModel
from lumen.shared.domain.value_objects import Money


class LessonMapper(BaseMapper[Lesson, LessonModel]):
    def __init__(self) -> None:
        super().__init__(Lesson, LessonModel)

    def to_domain(self, model: LessonModel) -> Lesson:
        return Lesson(
            id=model.id,
            tutor_id=model.tutor_id,
            workspace_id=model.workspace_id,
            title=model.title,
            description=model.description,
            meeting_url=model.meeting_url,
            google_meet_space=model.google_meet_space,
            scheduled_start=model.scheduled_start,
            duration_minutes=model.duration_minutes,
            status=LessonStatus(model.status),
            chargeable=model.chargeable,
            price=Money.of(model.price, model.currency),
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    def to_dict(self, entity: Lesson) -> dict[str, Any]:
        price = entity.price
        return super().to_dict(entity) | {
            "price": price.amount if price else None,
            "currency": price.currency if price else None,
            "status": entity.status.value,
        }


lesson_mapper = LessonMapper()
