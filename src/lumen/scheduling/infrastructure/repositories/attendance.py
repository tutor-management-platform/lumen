from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.core.db.mapper import BaseMapper
from lumen.scheduling.domain.attendance import LessonAttendance
from lumen.scheduling.domain.ports import LessonAttendanceRepository
from lumen.scheduling.infrastructure.models import LessonAttendanceModel, LessonModel
from lumen.shared.domain.ids import LessonId, TutorStudentId, UserId


class LessonAttendanceMapper(BaseMapper[LessonAttendance, LessonAttendanceModel]):
    def __init__(self) -> None:
        super().__init__(LessonAttendance, LessonAttendanceModel)

    def to_dict(self, entity: LessonAttendance) -> dict[str, Any]:
        return super().to_dict(entity) | {"status": entity.status.value}


lesson_attendance_mapper = LessonAttendanceMapper()


class SqlAlchemyLessonAttendanceRepository(LessonAttendanceRepository):
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def save(self, attendance: LessonAttendance) -> None:
        statement = insert(LessonAttendanceModel).values(
            **lesson_attendance_mapper.to_dict(attendance)
        )
        await self.session.execute(
            statement.on_conflict_do_update(
                index_elements=[
                    LessonAttendanceModel.lesson_id,
                    LessonAttendanceModel.tutor_student_id,
                ],
                set_={
                    "status": statement.excluded.status,
                    "chargeable": statement.excluded.chargeable,
                    "notified": statement.excluded.notified,
                },
            )
        )

    async def delete(self, lesson_id: LessonId, tutor_student_id: TutorStudentId) -> None:
        await self.session.execute(
            delete(LessonAttendanceModel).where(
                LessonAttendanceModel.lesson_id == lesson_id,
                LessonAttendanceModel.tutor_student_id == tutor_student_id,
            )
        )

    async def list_by_lesson(self, lesson_id: LessonId) -> list[LessonAttendance]:
        models = (
            (
                await self.session.execute(
                    select(LessonAttendanceModel)
                    .where(LessonAttendanceModel.lesson_id == lesson_id)
                    .order_by(LessonAttendanceModel.created_at)
                )
            )
            .scalars()
            .all()
        )
        return [lesson_attendance_mapper.to_domain(model) for model in models]

    async def list_uncharged_for_tutor(self, tutor_id: UserId) -> list[LessonAttendance]:
        models = (
            (
                await self.session.execute(
                    select(LessonAttendanceModel)
                    .join(LessonModel, LessonModel.id == LessonAttendanceModel.lesson_id)
                    .where(LessonModel.tutor_id == tutor_id, ~LessonAttendanceModel.chargeable)
                )
            )
            .scalars()
            .all()
        )
        return [lesson_attendance_mapper.to_domain(model) for model in models]
