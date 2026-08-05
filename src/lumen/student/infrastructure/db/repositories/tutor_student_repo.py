from sqlalchemy import ColumnElement, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.shared.domain.ids import StudentId, TutorId, TutorStudentId
from lumen.student.domain.entities import TutorStudent
from lumen.student.domain.enums import StudentStatus
from lumen.student.domain.interfaces.repositories import TutorStudentRepository
from lumen.student.infrastructure.db.mappers import tutor_student_mapper
from lumen.student.infrastructure.db.models import TutorStudentModel

UPDATABLE = ("notes", "custom_price", "currency", "status", "updated_at")


def _filters(tutor_id: TutorId, status: StudentStatus | None) -> list[ColumnElement[bool]]:
    filters: list[ColumnElement[bool]] = [TutorStudentModel.tutor_id == tutor_id]
    if status is not None:
        filters.append(TutorStudentModel.status == status.value)
    return filters


class SqlAlchemyTutorStudentRepository(TutorStudentRepository):
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def save(self, tutor_student: TutorStudent) -> None:
        statement = insert(TutorStudentModel).values(
            **tutor_student_mapper.to_columns(tutor_student)
        )
        await self.session.execute(
            statement.on_conflict_do_update(
                index_elements=[TutorStudentModel.id],
                set_={column: statement.excluded[column] for column in UPDATABLE},
            )
        )

    async def get_by_id(self, tutor_student_id: TutorStudentId) -> TutorStudent | None:
        model = await self.session.get(TutorStudentModel, tutor_student_id)
        return tutor_student_mapper.to_domain(model) if model else None

    async def exists(self, tutor_id: TutorId, student_id: StudentId) -> bool:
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
        self, tutor_id: TutorId, status: StudentStatus | None, limit: int, offset: int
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

    async def count_by_tutor(self, tutor_id: TutorId, status: StudentStatus | None) -> int:
        return (
            await self.session.execute(
                select(func.count())
                .select_from(TutorStudentModel)
                .where(*_filters(tutor_id, status))
            )
        ).scalar_one()
