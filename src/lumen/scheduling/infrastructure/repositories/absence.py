from collections.abc import Sequence

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.core.db.mapper import BaseMapper
from lumen.scheduling.domain.absence import LessonAbsence
from lumen.scheduling.domain.ports import LessonAbsenceRepository
from lumen.scheduling.infrastructure.models import LessonAbsenceModel, LessonModel
from lumen.shared.domain.ids import LessonId, TutorStudentId, UserId

lesson_absence_mapper = BaseMapper(LessonAbsence, LessonAbsenceModel)


class SqlAlchemyLessonAbsenceRepository(LessonAbsenceRepository):
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def save(self, absence: LessonAbsence) -> None:
        statement = insert(LessonAbsenceModel).values(**lesson_absence_mapper.to_dict(absence))
        await self.session.execute(
            statement.on_conflict_do_update(
                index_elements=[
                    LessonAbsenceModel.lesson_id,
                    LessonAbsenceModel.tutor_student_id,
                ],
                set_={
                    "chargeable": statement.excluded.chargeable,
                    "notified": statement.excluded.notified,
                },
            )
        )

    async def delete(self, lesson_id: LessonId, tutor_student_id: TutorStudentId) -> None:
        await self.session.execute(
            delete(LessonAbsenceModel).where(
                LessonAbsenceModel.lesson_id == lesson_id,
                LessonAbsenceModel.tutor_student_id == tutor_student_id,
            )
        )

    async def list_by_lesson(self, lesson_id: LessonId) -> list[LessonAbsence]:
        models = (
            (
                await self.session.execute(
                    select(LessonAbsenceModel)
                    .where(LessonAbsenceModel.lesson_id == lesson_id)
                    .order_by(LessonAbsenceModel.created_at)
                )
            )
            .scalars()
            .all()
        )
        return [lesson_absence_mapper.to_domain(model) for model in models]

    async def list_for_students(
        self, lesson_ids: Sequence[LessonId], tutor_student_ids: Sequence[TutorStudentId]
    ) -> list[LessonAbsence]:
        models = (
            (
                await self.session.execute(
                    select(LessonAbsenceModel).where(
                        LessonAbsenceModel.lesson_id.in_(lesson_ids),
                        LessonAbsenceModel.tutor_student_id.in_(tutor_student_ids),
                    )
                )
            )
            .scalars()
            .all()
        )
        return [lesson_absence_mapper.to_domain(model) for model in models]

    async def list_uncharged_for_tutor(self, tutor_id: UserId) -> list[LessonAbsence]:
        models = (
            (
                await self.session.execute(
                    select(LessonAbsenceModel)
                    .join(LessonModel, LessonModel.id == LessonAbsenceModel.lesson_id)
                    .where(LessonModel.tutor_id == tutor_id, ~LessonAbsenceModel.chargeable)
                )
            )
            .scalars()
            .all()
        )
        return [lesson_absence_mapper.to_domain(model) for model in models]
