from lumen.core.errors import AccessDeniedError
from lumen.identity.domain.enums import Role
from lumen.identity.domain.interfaces.security import AccessClaims
from lumen.shared.domain.ids import HomeworkId
from lumen.workspace.application.dto import HomeworkAccess
from lumen.workspace.application.usecases.get_owned_homework import GetOwnedHomeworkUseCase
from lumen.workspace.application.usecases.get_student_homework import GetStudentHomeworkUseCase


class GetReadableHomeworkUseCase:
    def __init__(
        self,
        get_owned_homework: GetOwnedHomeworkUseCase,
        get_student_homework: GetStudentHomeworkUseCase,
    ) -> None:
        self.get_owned_homework = get_owned_homework
        self.get_student_homework = get_student_homework

    async def __call__(self, claims: AccessClaims, homework_id: HomeworkId) -> HomeworkAccess:
        if claims.role is Role.TUTOR:
            homework = await self.get_owned_homework(claims.user_id, homework_id)
            return HomeworkAccess(homework=homework, tutor_id=claims.user_id)
        if claims.role is Role.STUDENT:
            return await self.get_student_homework(claims.user_id, homework_id)
        raise AccessDeniedError("Role not allowed to read homework")
