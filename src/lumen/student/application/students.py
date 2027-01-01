from dataclasses import dataclass

from pydantic import MISSING, BaseModel, ConfigDict, Field

from lumen.core.db.uow import UnitOfWork
from lumen.identity.application.users import GetUserSummariesUseCase, UserSummary
from lumen.identity.domain.ports import UserRepository
from lumen.shared.domain.ids import TutorStudentId, UserId
from lumen.shared.domain.value_objects import Money
from lumen.shared.errors import ResourceNotFoundError
from lumen.shared.pagination import Page, PageRequest
from lumen.student.domain.ports import TutorStudentRepository
from lumen.student.domain.student import MAX_NOTES_LENGTH, StudentStatus, TutorStudent


class UpdateStudentCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    notes: str | MISSING | None = Field(default=MISSING, max_length=MAX_NOTES_LENGTH)
    custom_lesson_price: Money | MISSING | None = MISSING


class StudentEntry(BaseModel):
    entry: TutorStudent
    student: UserSummary


@dataclass(frozen=True, slots=True)
class GetStudentDirectoryUseCase:
    tutor_student_repo: TutorStudentRepository
    user_repo: UserRepository

    async def __call__(
        self, tutor_id: UserId, status: StudentStatus | None, page_request: PageRequest
    ) -> Page[StudentEntry]:
        page = await self.tutor_student_repo.list_for_tutor(tutor_id, status, page_request)
        if not page.items:
            return Page(items=[], total=page.total)

        students = await self.user_repo.get_by_ids([entry.student_id for entry in page.items])
        by_id = {student.id: UserSummary.of(student) for student in students}

        items = [
            StudentEntry(entry=entry, student=by_id[entry.student_id])
            for entry in page.items
            if entry.student_id in by_id
        ]
        return Page(items=items, total=page.total)


@dataclass(frozen=True, slots=True)
class GetStudentDetailUseCase:
    tutor_student_repo: TutorStudentRepository
    user_repo: UserRepository

    async def __call__(self, tutor_id: UserId, tutor_student_id: TutorStudentId) -> StudentEntry:
        entry = await self.tutor_student_repo.get_for_tutor(tutor_id, tutor_student_id)
        student = await self.user_repo.get_by_id(entry.student_id)
        if student is None:
            raise ResourceNotFoundError("User", entry.student_id)

        return StudentEntry(entry=entry, student=UserSummary.of(student))


@dataclass(frozen=True, slots=True)
class GetStudentSummariesUseCase:
    tutor_student_repo: TutorStudentRepository
    get_users: GetUserSummariesUseCase

    async def __call__(
        self, tutor_student_ids: list[TutorStudentId]
    ) -> dict[TutorStudentId, UserSummary]:
        if not tutor_student_ids:
            return {}

        entries = await self.tutor_student_repo.get_by_ids(tutor_student_ids)
        users = await self.get_users([entry.student_id for entry in entries])
        user_by_id = {user.id: user for user in users}

        return {
            entry.id: user_by_id[entry.student_id]
            for entry in entries
            if entry.student_id in user_by_id
        }


@dataclass(frozen=True, slots=True)
class UpdateStudentUseCase:
    uow: UnitOfWork
    tutor_student_repo: TutorStudentRepository

    async def __call__(
        self, tutor_id: UserId, tutor_student_id: TutorStudentId, command: UpdateStudentCommand
    ) -> None:
        entry = await self.tutor_student_repo.get_for_tutor(tutor_id, tutor_student_id)

        entry.update(
            notes=command.notes if command.notes is not MISSING else entry.notes,
            custom_lesson_price=command.custom_lesson_price
            if command.custom_lesson_price is not MISSING
            else entry.custom_lesson_price,
        )
        await self.tutor_student_repo.update(entry)
        await self.uow.commit()


@dataclass(frozen=True, slots=True)
class ArchiveStudentUseCase:
    uow: UnitOfWork
    tutor_student_repo: TutorStudentRepository

    async def __call__(self, tutor_id: UserId, tutor_student_id: TutorStudentId) -> None:
        entry = await self.tutor_student_repo.get_for_tutor(tutor_id, tutor_student_id)
        entry.archive()
        await self.tutor_student_repo.update(entry)
        await self.uow.commit()


@dataclass(frozen=True, slots=True)
class ActivateStudentUseCase:
    uow: UnitOfWork
    tutor_student_repo: TutorStudentRepository

    async def __call__(self, tutor_id: UserId, tutor_student_id: TutorStudentId) -> None:
        entry = await self.tutor_student_repo.get_for_tutor(tutor_id, tutor_student_id)
        entry.activate()
        await self.tutor_student_repo.update(entry)
        await self.uow.commit()


@dataclass(frozen=True, slots=True)
class GetTutorStudentIdsByStudentUseCase:
    tutor_student_repo: TutorStudentRepository

    async def __call__(self, student_id: UserId) -> list[TutorStudentId]:
        return await self.tutor_student_repo.list_ids_by_student(student_id, StudentStatus.ACTIVE)
