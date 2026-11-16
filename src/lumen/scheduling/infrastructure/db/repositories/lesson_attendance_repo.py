from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.scheduling.domain.entities import LessonAttendance
from lumen.scheduling.domain.interfaces.repositories import LessonAttendanceRepository
from lumen.scheduling.infrastructure.db.mappers import lesson_attendance_mapper
from lumen.scheduling.infrastructure.db.models import LessonAttendanceModel, LessonModel
from lumen.shared.domain.ids import LessonId, TutorStudentId, UserId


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

    async def list_uncharged_by_tutor(self, tutor_id: UserId) -> list[LessonAttendance]:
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
