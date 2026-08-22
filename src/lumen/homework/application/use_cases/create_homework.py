from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import AuthorizationError
from lumen.homework.application.dto import CreateHomeworkCommand
from lumen.homework.domain.entities.homework import Homework
from lumen.homework.domain.repositories import HomeworkRepository
from lumen.shared.domain.ids import UserId
from lumen.student.domain.interfaces.repositories.tutor_student_repo import TutorStudentRepository


class CreateHomeworkUseCase:
    def __init__(
        self,
        homework_repo: HomeworkRepository,
        student_repo: TutorStudentRepository,
        uow: UnitOfWork,
    ) -> None:
        self.homework_repo = homework_repo
        self.student_repo = student_repo
        self.uow = uow

    async def __call__(self, tutor_id: UserId, command: CreateHomeworkCommand) -> Homework:
        # Verify the student belongs to the tutor
        student = await self.student_repo.get_by_id(command.tutor_student_id)
        if not student or student.tutor_id != tutor_id:
            raise AuthorizationError("Student not found or doesn't belong to the tutor")

        # In this backend, we don't have student.name directly on TutorStudent
        # The homework response will resolve the student name in the repository query!

        homework = Homework(
            tutor_student_id=command.tutor_student_id,
            title=command.title,
            description=command.description,
            due_date=command.due_date,
            status=command.status,
            student_name=None, # Will be resolved on fetch
        )

        async with self.uow:
            await self.homework_repo.save(homework)
            await self.uow.commit()

        return homework
