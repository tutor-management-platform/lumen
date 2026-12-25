from lumen.core.errors import ResourceNotFoundError
from lumen.core.usecase import UseCase
from lumen.shared.domain.ids import HomeworkId, TutorStudentId, UserId
from lumen.workspace.application.dto import StudentHomework
from lumen.workspace.domain.interfaces.repositories import (
    WorkspaceMembershipRepository,
    WorkspaceRepository,
)
from lumen.workspace.domain.interfaces.repositories.homework_repo import HomeworkRepository


class GetStudentHomeworkUseCase:
    def __init__(
        self,
        homework_repo: HomeworkRepository,
        workspace_repo: WorkspaceRepository,
        membership_repo: WorkspaceMembershipRepository,
        get_tutor_student_ids: UseCase[[UserId], list[TutorStudentId]],
    ) -> None:
        self.homework_repo = homework_repo
        self.workspace_repo = workspace_repo
        self.membership_repo = membership_repo
        self.get_tutor_student_ids = get_tutor_student_ids

    async def __call__(self, student_id: UserId, homework_id: HomeworkId) -> StudentHomework:
        homework = await self.homework_repo.get_by_id(homework_id)
        if homework is None:
            raise ResourceNotFoundError("Homework", homework_id)
        membership = await self.membership_repo.find_active_among(
            homework.workspace_id, await self.get_tutor_student_ids(student_id)
        )
        workspace = await self.workspace_repo.get_by_id(homework.workspace_id)
        if membership is None or workspace is None:
            raise ResourceNotFoundError("Homework", homework_id)
        return StudentHomework(
            homework=homework,
            tutor_id=workspace.tutor_id,
            tutor_student_id=membership.tutor_student_id,
            workspace_active=workspace.is_active,
        )
