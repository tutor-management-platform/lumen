from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.core.schemas.pagination import PageRequest, PageResponse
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
            select(HomeworkModel, UserModel.full_name)
            .join(TutorStudentModel, TutorStudentModel.id == HomeworkModel.tutor_student_id)
            .join(UserModel, UserModel.id == TutorStudentModel.student_id)
            .where(HomeworkModel.id == homework_id)
            .where(TutorStudentModel.tutor_id == tutor_id)
        )
        result = (await self.session.execute(stmt)).first()
        if not result:
            return None

        model, student_name = result
        return to_domain(model, student_name=student_name)

    async def get_all(
        self, tutor_id: UserId, status: HomeworkStatus | None, page: PageRequest
    ) -> PageResponse[Homework]:
        stmt = (
            select(HomeworkModel, UserModel.full_name)
            .join(TutorStudentModel, TutorStudentModel.id == HomeworkModel.tutor_student_id)
            .join(UserModel, UserModel.id == TutorStudentModel.student_id)
            .where(TutorStudentModel.tutor_id == tutor_id)
        )

        if status:
            stmt = stmt.where(HomeworkModel.status == status.value)

        total_elements = (
            await self.session.execute(
                select(func.count()).select_from(stmt.subquery())
            )
        ).scalar_one()

        stmt = stmt.order_by(HomeworkModel.due_date.asc().nulls_last())
        stmt = stmt.limit(page.limit).offset(page.offset)
        
        result = await self.session.execute(stmt)
        content = []
        for row in result:
            model, student_name = row
            content.append(to_domain(model, student_name=student_name))

        return PageResponse.of(content, page, total_elements)

    async def get_all_for_student(
        self, student_id: UserId, status: HomeworkStatus | None, page: PageRequest
    ) -> PageResponse[Homework]:
        stmt = (
            select(HomeworkModel, UserModel.full_name)
            .join(TutorStudentModel, TutorStudentModel.id == HomeworkModel.tutor_student_id)
            .join(UserModel, UserModel.id == TutorStudentModel.tutor_id) # Get tutor name
            .where(TutorStudentModel.student_id == student_id)
        )

        if status:
            stmt = stmt.where(HomeworkModel.status == status.value)

        total_elements = (
            await self.session.execute(
                select(func.count()).select_from(stmt.subquery())
            )
        ).scalar_one()

        stmt = stmt.order_by(HomeworkModel.due_date.asc().nulls_last())
        stmt = stmt.limit(page.limit).offset(page.offset)
        
        result = await self.session.execute(stmt)
        content = []
        for row in result:
            model, tutor_name = row
            # Since the frontend might use student_name to display the related person, 
            # we populate it with the tutor_name for students.
            content.append(to_domain(model, student_name=tutor_name))

        return PageResponse.of(content, page, total_elements)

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
