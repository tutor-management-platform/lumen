from pydantic import BaseModel, ConfigDict, Field

from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import ResourceNotFoundError
from lumen.core.schemas.pagination import PageResponse
from lumen.identity.application.users import UserSummary
from lumen.identity.domain.ports import UserRepository
from lumen.shared.domain.ids import TutorStudentId, UserId
from lumen.shared.domain.value_objects import Money
from lumen.shared.pagination import PageRequest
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
    ) -> PageResponse[StudentEntry]:
        total = await self.tutor_student_repo.count_by_tutor(tutor_id, status)
        entries = await self.tutor_student_repo.list_by_tutor(
            tutor_id, status, page_request.limit, page_request.offset
        )
        if not entries:
            return PageResponse.of([], page_request, total)

        students = await self.user_repo.get_by_ids([entry.student_id for entry in entries])
        by_id = {student.id: UserSummary.of(student) for student in students}

        content = [
            StudentEntry(entry=entry, student=by_id[entry.student_id])
            for entry in entries
            if entry.student_id in by_id
        ]
        return PageResponse.of(content, page_request, total)


class GetStudentDetailUseCase:
    def __init__(
        self,
        tutor_student_repo: TutorStudentRepository,
        user_repo: UserRepository,
    ) -> None:
        self.tutor_student_repo = tutor_student_repo
        self.user_repo = user_repo

    async def __call__(self, tutor_id: UserId, tutor_student_id: TutorStudentId) -> StudentEntry:
        entry = await self.tutor_student_repo.get_by_id(tutor_student_id)
        if entry is None or entry.tutor_id != tutor_id:
            raise ResourceNotFoundError("TutorStudent", tutor_student_id)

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
        entry = await self.tutor_student_repo.get_by_id(tutor_student_id)
        if entry is None or entry.tutor_id != tutor_id:
            raise ResourceNotFoundError("TutorStudent", tutor_student_id)

        entry.update(notes=command.notes, custom_lesson_price=command.custom_lesson_price)
        await self.tutor_student_repo.update(entry)
        await self.uow.commit()


class ArchiveStudentUseCase:
    def __init__(self, uow: UnitOfWork, tutor_student_repo: TutorStudentRepository) -> None:
        self.uow = uow
        self.tutor_student_repo = tutor_student_repo

    async def __call__(self, tutor_id: UserId, tutor_student_id: TutorStudentId) -> None:
        entry = await self.tutor_student_repo.get_by_id(tutor_student_id)
        if entry is None or entry.tutor_id != tutor_id:
            raise ResourceNotFoundError("TutorStudent", tutor_student_id)

        entry.archive()
        await self.tutor_student_repo.update(entry)
        await self.uow.commit()


class ActivateStudentUseCase:
    def __init__(self, uow: UnitOfWork, tutor_student_repo: TutorStudentRepository) -> None:
        self.uow = uow
        self.tutor_student_repo = tutor_student_repo

    async def __call__(self, tutor_id: UserId, tutor_student_id: TutorStudentId) -> None:
        entry = await self.tutor_student_repo.get_by_id(tutor_student_id)
        if entry is None or entry.tutor_id != tutor_id:
            raise ResourceNotFoundError("TutorStudent", tutor_student_id)

        entry.activate()
        await self.tutor_student_repo.update(entry)
        await self.uow.commit()


class GetTutorStudentIdsByStudentUseCase:
    def __init__(self, tutor_student_repo: TutorStudentRepository) -> None:
        self.tutor_student_repo = tutor_student_repo

    async def __call__(self, student_id: UserId) -> list[TutorStudentId]:
        return await self.tutor_student_repo.list_ids_by_student(student_id, StudentStatus.ACTIVE)
