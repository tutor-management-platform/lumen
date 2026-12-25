from pydantic import BaseModel, ConfigDict, Field

from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import ResourceNotFoundError
from lumen.identity.application.users import UserSummary
from lumen.identity.domain.ports import UserRepository
from lumen.shared.domain.ids import TutorStudentId, UserId
from lumen.shared.domain.value_objects import Money
from lumen.shared.pagination import Page, PageRequest
from lumen.student.domain.ports import TutorStudentRepository
from lumen.student.domain.student import MAX_NOTES_LENGTH, StudentStatus, TutorStudent


class UpdateStudentCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    notes: str | None = Field(default=None, max_length=MAX_NOTES_LENGTH)
    custom_lesson_price: Money | None = None


class StudentEntry(BaseModel):
    entry: TutorStudent
    student: UserSummary


class GetStudentDirectoryUseCase:
    def __init__(
        self,
        tutor_student_repo: TutorStudentRepository,
        user_repo: UserRepository,
    ) -> None:
        self.tutor_student_repo = tutor_student_repo
        self.user_repo = user_repo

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


class GetStudentDetailUseCase:
    def __init__(
        self,
        tutor_student_repo: TutorStudentRepository,
        user_repo: UserRepository,
    ) -> None:
        self.tutor_student_repo = tutor_student_repo
        self.user_repo = user_repo

    async def __call__(self, tutor_id: UserId, tutor_student_id: TutorStudentId) -> StudentEntry:
        entry = await self.tutor_student_repo.get_for_tutor(tutor_id, tutor_student_id)
        student = await self.user_repo.get_by_id(entry.student_id)
        if student is None:
            raise ResourceNotFoundError("User", entry.student_id)

        return StudentEntry(entry=entry, student=UserSummary.of(student))


class UpdateStudentUseCase:
    def __init__(self, uow: UnitOfWork, tutor_student_repo: TutorStudentRepository) -> None:
        self.uow = uow
        self.tutor_student_repo = tutor_student_repo

    async def __call__(
        self, tutor_id: UserId, tutor_student_id: TutorStudentId, command: UpdateStudentCommand
    ) -> None:
        entry = await self.tutor_student_repo.get_for_tutor(tutor_id, tutor_student_id)
        entry.update(notes=command.notes, custom_lesson_price=command.custom_lesson_price)
        await self.tutor_student_repo.update(entry)
        await self.uow.commit()


class ArchiveStudentUseCase:
    def __init__(self, uow: UnitOfWork, tutor_student_repo: TutorStudentRepository) -> None:
        self.uow = uow
        self.tutor_student_repo = tutor_student_repo

    async def __call__(self, tutor_id: UserId, tutor_student_id: TutorStudentId) -> None:
        entry = await self.tutor_student_repo.get_for_tutor(tutor_id, tutor_student_id)
        entry.archive()
        await self.tutor_student_repo.update(entry)
        await self.uow.commit()


class ActivateStudentUseCase:
    def __init__(self, uow: UnitOfWork, tutor_student_repo: TutorStudentRepository) -> None:
        self.uow = uow
        self.tutor_student_repo = tutor_student_repo

    async def __call__(self, tutor_id: UserId, tutor_student_id: TutorStudentId) -> None:
        entry = await self.tutor_student_repo.get_for_tutor(tutor_id, tutor_student_id)
        entry.activate()
        await self.tutor_student_repo.update(entry)
        await self.uow.commit()


class GetTutorStudentIdsByStudentUseCase:
    def __init__(self, tutor_student_repo: TutorStudentRepository) -> None:
        self.tutor_student_repo = tutor_student_repo

    async def __call__(self, student_id: UserId) -> list[TutorStudentId]:
        return await self.tutor_student_repo.list_ids_by_student(student_id, StudentStatus.ACTIVE)
