from lumen.core.db.uow import UnitOfWork
from lumen.core.usecase import UseCase
from lumen.identity.domain.entities import TutorProfile
from lumen.scheduling.application.calendar import LessonCalendarQueue
from lumen.scheduling.application.dto import CreateLessonCommand
from lumen.scheduling.domain.entities import Lesson
from lumen.scheduling.domain.interfaces.repositories import LessonRepository
from lumen.shared.domain.ids import UserId, WorkspaceId
from lumen.workspace.domain.entities import Workspace


class CreateLessonUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        lesson_repo: LessonRepository,
        calendar_queue: LessonCalendarQueue,
        get_workspace: UseCase[[UserId, WorkspaceId], Workspace],
        get_profile: UseCase[[UserId], TutorProfile | None],
    ) -> None:
        self.uow = uow
        self.lesson_repo = lesson_repo
        self.calendar_queue = calendar_queue
        self.get_workspace = get_workspace
        self.get_profile = get_profile

    async def __call__(self, tutor_id: UserId, command: CreateLessonCommand) -> Lesson:
        price = command.price
        if command.workspace_id is not None:
            workspace = await self.get_workspace(tutor_id, command.workspace_id)
            price = price or workspace.lesson_price
        if price is None:
            profile = await self.get_profile(tutor_id)
            price = profile.default_lesson_price if profile else None

        meeting_url = command.meeting_url or None
        lesson = Lesson(
            tutor_id=tutor_id,
            workspace_id=command.workspace_id,
            title=command.title,
            description=command.description,
            meeting_url=meeting_url,
            meeting_platform=command.meeting_platform if meeting_url else None,
            meeting_id=command.meeting_id if meeting_url else None,
            scheduled_start=command.scheduled_start,
            duration_minutes=command.duration_minutes,
            price=price,
        )
        await self.lesson_repo.create(lesson)
        await self.calendar_queue.enqueue(tutor_id, lesson.id)
        await self.uow.commit()

        return lesson
