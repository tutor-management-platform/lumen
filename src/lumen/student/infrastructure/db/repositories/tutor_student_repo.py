from sqlalchemy import ColumnElement, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.shared.domain.ids import TutorStudentId, UserId
from lumen.student.domain.entities import TutorStudent
from lumen.student.domain.enums import StudentStatus
from lumen.student.domain.interfaces.repositories import TutorStudentRepository
from lumen.student.infrastructure.db.mappers import tutor_student_mapper
from lumen.student.infrastructure.db.models import TutorStudentModel


def _filters(tutor_id: UserId, status: StudentStatus | None) -> list[ColumnElement[bool]]:
    filters: list[ColumnElement[bool]] = [TutorStudentModel.tutor_id == tutor_id]
    if status is not None:
        filters.append(TutorStudentModel.status == status.value)
    return filters


class SqlAlchemyTutorStudentRepository(TutorStudentRepository):
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, tutor_student: TutorStudent) -> None:
        await self.session.execute(
            insert(TutorStudentModel).values(**tutor_student_mapper.to_dict(tutor_student))
        )

    async def update(self, tutor_student: TutorStudent) -> None:
        values = tutor_student_mapper.to_dict(tutor_student)
        await self.session.execute(
            update(TutorStudentModel)
            .where(TutorStudentModel.id == values.pop("id"))
            .values(**values)
        )

    async def get_by_id(self, tutor_student_id: TutorStudentId) -> TutorStudent | None:
        model = await self.session.get(TutorStudentModel, tutor_student_id)
        return tutor_student_mapper.to_domain(model) if model else None

    async def get_by_ids(self, tutor_student_ids: list[TutorStudentId]) -> list[TutorStudent]:
        models = (
            (
                await self.session.execute(
                    select(TutorStudentModel).where(TutorStudentModel.id.in_(tutor_student_ids))
                )
            )
            .scalars()
            .all()
        )
        return [tutor_student_mapper.to_domain(model) for model in models]

    async def exists(self, *, tutor_id: UserId, student_id: UserId) -> bool:
        found = (
            await self.session.execute(
                select(TutorStudentModel.id).where(
                    TutorStudentModel.tutor_id == tutor_id,
                    TutorStudentModel.student_id == student_id,
                )
            )
        ).scalar_one_or_none()
        return found is not None

    async def list_by_tutor(
        self, tutor_id: UserId, status: StudentStatus | None, limit: int, offset: int
    ) -> list[TutorStudent]:
        models = (
            (
                await self.session.execute(
                    select(TutorStudentModel)
                    .where(*_filters(tutor_id, status))
                    .order_by(TutorStudentModel.created_at.desc())
                    .limit(limit)
                    .offset(offset)
                )
            )
            .scalars()
            .all()
        )
        return [tutor_student_mapper.to_domain(model) for model in models]

    async def count_by_tutor(self, tutor_id: UserId, status: StudentStatus | None) -> int:
        return (
            await self.session.execute(
                select(func.count())
                .select_from(TutorStudentModel)
                .where(*_filters(tutor_id, status))
            )
        ).scalar_one()

    async def list_ids_by_student(
        self, student_id: UserId, status: StudentStatus | None
    ) -> list[TutorStudentId]:
        query = select(TutorStudentModel.id).where(TutorStudentModel.student_id == student_id)
        if status is not None:
            query = query.where(TutorStudentModel.status == status.value)
        ids = (await self.session.execute(query)).scalars().all()
        return [TutorStudentId(id) for id in ids]
