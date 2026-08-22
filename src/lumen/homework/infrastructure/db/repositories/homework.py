from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.core.db.pagination import paginate
from lumen.core.schemas.pagination import Page, PageRequest
from lumen.homework.domain.entities.homework import Homework
from lumen.homework.domain.enums import HomeworkStatus
from lumen.homework.domain.repositories import HomeworkRepository
from lumen.homework.infrastructure.db.mappers.homework import to_domain, to_model
from lumen.homework.infrastructure.db.models.homework import HomeworkModel
from lumen.identity.infrastructure.db.models import UserModel
from lumen.shared.domain.ids import HomeworkId, TutorStudentId, UserId
from lumen.student.infrastructure.db.models.tutor_student import TutorStudentModel


class SQLAlchemyHomeworkRepository(HomeworkRepository):
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_id(self, tutor_id: UserId, homework_id: HomeworkId) -> Homework | None:
        stmt = (
            select(HomeworkModel, UserModel.first_name, UserModel.last_name)
            .join(TutorStudentModel, TutorStudentModel.id == HomeworkModel.tutor_student_id)
            .join(UserModel, UserModel.id == TutorStudentModel.student_id)
            .where(HomeworkModel.id == homework_id)
            .where(TutorStudentModel.tutor_id == tutor_id)
        )
        result = (await self.session.execute(stmt)).first()
        if not result:
            return None

        model, first_name, last_name = result
        student_name = f"{first_name} {last_name}".strip()
        return to_domain(model, student_name=student_name)

    async def get_all(
        self, tutor_id: UserId, status: HomeworkStatus | None, page: PageRequest
    ) -> Page[Homework]:
        stmt = (
            select(HomeworkModel, UserModel.first_name, UserModel.last_name)
            .join(TutorStudentModel, TutorStudentModel.id == HomeworkModel.tutor_student_id)
            .join(UserModel, UserModel.id == TutorStudentModel.student_id)
            .where(TutorStudentModel.tutor_id == tutor_id)
        )

        if status:
            stmt = stmt.where(HomeworkModel.status == status.value)

        stmt = stmt.order_by(HomeworkModel.due_date.asc().nulls_last())

        def map_row(row) -> Homework:
            model, first_name, last_name = row
            student_name = f"{first_name} {last_name}".strip()
            return to_domain(model, student_name=student_name)

        return await paginate(self.session, stmt, page, map_row)

    async def save(self, homework: Homework) -> None:
        model = HomeworkModel(**to_model(homework))
        self.session.add(model)
        await self.session.flush()

    async def update(self, homework: Homework) -> None:
        model = HomeworkModel(**to_model(homework))
        await self.session.merge(model)
        await self.session.flush()

    async def delete(self, homework_id: HomeworkId) -> None:
        stmt = delete(HomeworkModel).where(HomeworkModel.id == homework_id)
        await self.session.execute(stmt)
        await self.session.flush()
