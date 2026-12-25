import logging
from typing import assert_never

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import InvalidStateError, ResourceNotFoundError, StorageUnavailableError
from lumen.core.schemas.pagination import PageResponse
from lumen.core.storage import FileStorage
from lumen.core.usecase import UseCase
from lumen.identity.application.ports import AccessClaims
from lumen.identity.domain.user import Role
from lumen.shared.domain.ids import HomeworkId, TutorStudentId, UserId, WorkspaceId
from lumen.shared.pagination import PageRequest
from lumen.workspace.application.workspaces import GetAccessibleWorkspaceIdsUseCase
from lumen.workspace.domain.homework import Homework, HomeworkStatus
from lumen.workspace.domain.ports import (
    HomeworkRepository,
    WorkspaceMembershipRepository,
    WorkspaceRepository,
)

log = logging.getLogger(__name__)


class CreateHomeworkCommand(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    workspace_id: WorkspaceId
    title: str = Field(min_length=1, max_length=255)
    description: str = Field(max_length=10000)
    due_date: AwareDatetime | None = None
    status: HomeworkStatus = HomeworkStatus.TODO


class UpdateHomeworkCommand(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=10000)
    due_date: AwareDatetime | None = None
    status: HomeworkStatus | None = None


class HomeworkAccess(BaseModel):
    model_config = ConfigDict(frozen=True)

    homework: Homework
    tutor_id: UserId


class StudentHomework(HomeworkAccess):
    tutor_student_id: TutorStudentId
    workspace_active: bool

    def ensure_writable(self) -> None:
        if not self.workspace_active:
            raise InvalidStateError("Workspace is archived")


class CreateHomeworkUseCase:
    def __init__(
        self,
        homework_repo: HomeworkRepository,
        workspace_repo: WorkspaceRepository,
        uow: UnitOfWork,
    ) -> None:
        self.homework_repo = homework_repo
        self.workspace_repo = workspace_repo
        self.uow = uow

    async def __call__(self, tutor_id: UserId, command: CreateHomeworkCommand) -> Homework:
        workspace = await self.workspace_repo.get_by_id(command.workspace_id)
        if not workspace or workspace.tutor_id != tutor_id:
            raise ResourceNotFoundError("Workspace", command.workspace_id)

        homework = Homework(
            workspace_id=command.workspace_id,
            title=command.title,
            description=command.description,
            due_date=command.due_date,
            status=command.status,
        )

        await self.homework_repo.save(homework)
        await self.uow.commit()

        return homework


class UpdateHomeworkUseCase:
    def __init__(
        self,
        homework_repo: HomeworkRepository,
        workspace_repo: WorkspaceRepository,
        uow: UnitOfWork,
    ) -> None:
        self.homework_repo = homework_repo
        self.workspace_repo = workspace_repo
        self.uow = uow

    async def __call__(
        self, tutor_id: UserId, homework_id: HomeworkId, command: UpdateHomeworkCommand
    ) -> None:
        homework = await self.homework_repo.get_by_id(homework_id)
        if not homework:
            raise ResourceNotFoundError("Homework", homework_id)

        workspace = await self.workspace_repo.get_by_id(homework.workspace_id)
        if not workspace or workspace.tutor_id != tutor_id:
            raise ResourceNotFoundError("Homework", homework_id)

        homework.update(
            title=command.title,
            description=command.description,
            due_date=command.due_date,
            status=command.status,
        )

        await self.homework_repo.update(homework)
        await self.uow.commit()


class DeleteHomeworkUseCase:
    def __init__(
        self,
        homework_repo: HomeworkRepository,
        workspace_repo: WorkspaceRepository,
        uow: UnitOfWork,
        storage: FileStorage,
    ) -> None:
        self.homework_repo = homework_repo
        self.workspace_repo = workspace_repo
        self.uow = uow
        self.storage = storage

    async def __call__(self, tutor_id: UserId, homework_id: HomeworkId) -> None:
        homework = await self.homework_repo.get_by_id(homework_id)
        if not homework:
            raise ResourceNotFoundError("Homework", homework_id)

        workspace = await self.workspace_repo.get_by_id(homework.workspace_id)
        if not workspace or workspace.tutor_id != tutor_id:
            raise ResourceNotFoundError("Homework", homework_id)

        await self.homework_repo.delete(homework.id)
        await self.uow.commit()

        prefix = f"homeworks/{homework.id}"
        try:
            for key in await self.storage.list_object_keys(prefix):
                await self.storage.delete_object(key)
        except StorageUnavailableError:
            log.warning("Left files of a deleted homework in storage under %s", prefix)


class GetHomeworksUseCase:
    def __init__(
        self,
        homework_repo: HomeworkRepository,
        get_accessible_workspace_ids: GetAccessibleWorkspaceIdsUseCase,
    ) -> None:
        self.homework_repo = homework_repo
        self.get_accessible_workspace_ids = get_accessible_workspace_ids

    async def __call__(
        self,
        claims: AccessClaims,
        workspace_id: WorkspaceId | None,
        status: HomeworkStatus | None,
        page: PageRequest,
    ) -> PageResponse[Homework]:
        workspace_ids = await self.get_accessible_workspace_ids(claims)
        if workspace_id is not None:
            if workspace_id not in workspace_ids:
                raise ResourceNotFoundError("Workspace", workspace_id)
            workspace_ids = [workspace_id]

        if not workspace_ids:
            return PageResponse.of([], page, 0)
        return await self.homework_repo.get_all(workspace_ids, status, page)


class GetOwnedHomeworkUseCase:
    def __init__(
        self, homework_repo: HomeworkRepository, workspace_repo: WorkspaceRepository
    ) -> None:
        self.homework_repo = homework_repo
        self.workspace_repo = workspace_repo

    async def __call__(self, tutor_id: UserId, homework_id: HomeworkId) -> Homework:
        homework = await self.homework_repo.get_by_id(homework_id)
        if homework is None:
            raise ResourceNotFoundError("Homework", homework_id)
        workspace = await self.workspace_repo.get_by_id(homework.workspace_id)
        if workspace is None or workspace.tutor_id != tutor_id:
            raise ResourceNotFoundError("Homework", homework_id)
        return homework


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


class GetReadableHomeworkUseCase:
    def __init__(
        self,
        get_owned_homework: GetOwnedHomeworkUseCase,
        get_student_homework: GetStudentHomeworkUseCase,
    ) -> None:
        self.get_owned_homework = get_owned_homework
        self.get_student_homework = get_student_homework

    async def __call__(self, claims: AccessClaims, homework_id: HomeworkId) -> HomeworkAccess:
        match claims.role:
            case Role.TUTOR:
                homework = await self.get_owned_homework(claims.user_id, homework_id)
                return HomeworkAccess(homework=homework, tutor_id=claims.user_id)
            case Role.STUDENT:
                return await self.get_student_homework(claims.user_id, homework_id)
            case _:
                assert_never(claims.role)
