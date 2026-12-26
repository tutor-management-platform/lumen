import logging
from dataclasses import dataclass
from typing import assert_never

from pydantic import MISSING, AwareDatetime, BaseModel, ConfigDict, Field

from lumen.core.db.uow import UnitOfWork
from lumen.core.storage import FileStorage
from lumen.identity.application.ports import AccessClaims
from lumen.identity.domain.user import Role
from lumen.shared.domain.ids import HomeworkId, UserId, WorkspaceId
from lumen.shared.errors import StorageUnavailableError
from lumen.shared.pagination import Page, PageRequest
from lumen.student.application.students import GetTutorStudentIdsByStudentUseCase
from lumen.workspace.domain.homework import (
    Homework,
    HomeworkAccess,
    HomeworkStatus,
    StudentHomework,
)
from lumen.workspace.domain.ports import HomeworkRepository, WorkspaceRepository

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

    title: str | MISSING = Field(default=MISSING, min_length=1, max_length=255)
    description: str | MISSING = Field(default=MISSING, max_length=10000)
    due_date: AwareDatetime | MISSING | None = MISSING
    status: HomeworkStatus | MISSING = MISSING


@dataclass(frozen=True, slots=True)
class CreateHomeworkUseCase:
    homework_repo: HomeworkRepository
    workspace_repo: WorkspaceRepository
    uow: UnitOfWork

    async def __call__(self, tutor_id: UserId, command: CreateHomeworkCommand) -> Homework:
        await self.workspace_repo.get_for_tutor(tutor_id, command.workspace_id)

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


@dataclass(frozen=True, slots=True)
class UpdateHomeworkUseCase:
    homework_repo: HomeworkRepository
    uow: UnitOfWork

    async def __call__(
        self, tutor_id: UserId, homework_id: HomeworkId, command: UpdateHomeworkCommand
    ) -> None:
        homework = await self.homework_repo.get_for_tutor(tutor_id, homework_id)

        homework.update(
            title=command.title if command.title is not MISSING else homework.title,
            description=command.description
            if command.description is not MISSING
            else homework.description,
            due_date=command.due_date if command.due_date is not MISSING else homework.due_date,
            status=command.status if command.status is not MISSING else homework.status,
        )

        await self.homework_repo.update(homework)
        await self.uow.commit()


@dataclass(frozen=True, slots=True)
class DeleteHomeworkUseCase:
    homework_repo: HomeworkRepository
    uow: UnitOfWork
    storage: FileStorage

    async def __call__(self, tutor_id: UserId, homework_id: HomeworkId) -> None:
        homework = await self.homework_repo.get_for_tutor(tutor_id, homework_id)

        await self.homework_repo.delete(homework.id)
        await self.uow.commit()

        prefix = f"homeworks/{homework.id}"
        try:
            for key in await self.storage.list_object_keys(prefix):
                await self.storage.delete_object(key)
        except StorageUnavailableError:
            log.warning("Left files of a deleted homework in storage under %s", prefix)


@dataclass(frozen=True, slots=True)
class GetHomeworksUseCase:
    homework_repo: HomeworkRepository
    workspace_repo: WorkspaceRepository
    get_tutor_student_ids: GetTutorStudentIdsByStudentUseCase

    async def __call__(
        self,
        claims: AccessClaims,
        workspace_id: WorkspaceId | None,
        status: HomeworkStatus | None,
        page: PageRequest,
    ) -> Page[Homework]:
        match claims.role:
            case Role.TUTOR:
                if workspace_id is not None:
                    await self.workspace_repo.get_for_tutor(claims.user_id, workspace_id)
                return await self.homework_repo.list_for_tutor(
                    claims.user_id, workspace_id, status, page
                )
            case Role.STUDENT:
                ids = await self.get_tutor_student_ids(claims.user_id)
                if workspace_id is not None:
                    await self.workspace_repo.get_for_student(ids, workspace_id)
                return await self.homework_repo.list_for_student(ids, workspace_id, status, page)
            case _:
                assert_never(claims.role)


@dataclass(frozen=True, slots=True)
class GetStudentHomeworkUseCase:
    homework_repo: HomeworkRepository
    get_tutor_student_ids: GetTutorStudentIdsByStudentUseCase

    async def __call__(self, student_id: UserId, homework_id: HomeworkId) -> StudentHomework:
        return await self.homework_repo.get_for_student(
            await self.get_tutor_student_ids(student_id), homework_id
        )


@dataclass(frozen=True, slots=True)
class GetReadableHomeworkUseCase:
    homework_repo: HomeworkRepository
    get_student_homework: GetStudentHomeworkUseCase

    async def __call__(self, claims: AccessClaims, homework_id: HomeworkId) -> HomeworkAccess:
        match claims.role:
            case Role.TUTOR:
                homework = await self.homework_repo.get_for_tutor(claims.user_id, homework_id)
                return HomeworkAccess(homework=homework, tutor_id=claims.user_id)
            case Role.STUDENT:
                return await self.get_student_homework(claims.user_id, homework_id)
            case _:
                assert_never(claims.role)
