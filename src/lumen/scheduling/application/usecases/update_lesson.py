from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import ResourceNotFoundError
from lumen.core.usecase import UseCase
from lumen.scheduling.application.calendar import LessonCalendarQueue
from lumen.scheduling.application.dto import UpdateLessonCommand
from lumen.scheduling.domain.entities import Lesson
from lumen.scheduling.domain.interfaces.repositories import LessonRepository
from lumen.shared.domain.ids import LessonId, UserId, WorkspaceId
from lumen.workspace.domain.entities import Workspace


class UpdateLessonUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        lesson_repo: LessonRepository,
        calendar_queue: LessonCalendarQueue,
        get_workspace: UseCase[[UserId, WorkspaceId], Workspace],
    ) -> None:
        self.uow = uow
        self.lesson_repo = lesson_repo
        self.calendar_queue = calendar_queue
        self.get_workspace = get_workspace

    async def __call__(
        self, tutor_id: UserId, lesson_id: LessonId, command: UpdateLessonCommand
    ) -> Lesson:
        lesson = await self.lesson_repo.get_by_id(lesson_id)
        if lesson is None or lesson.tutor_id != tutor_id:
            raise ResourceNotFoundError("Lesson", lesson_id)

        if command.workspace_id is not None:
            await self.get_workspace(tutor_id, command.workspace_id)

        changes = {field: getattr(command, field) for field in command.model_fields_set}
        lesson.update(
            workspace_id=changes.get("workspace_id", lesson.workspace_id),
            title=changes.get("title", lesson.title),
            description=changes.get("description", lesson.description),
            meeting_url=changes.get("meeting_url", lesson.meeting_url),
            scheduled_start=command.scheduled_start or lesson.scheduled_start,
            duration_minutes=command.duration_minutes or lesson.duration_minutes,
            price=changes.get("price", lesson.price),
            meeting_platform=command.meeting_platform,
            meeting_id=command.meeting_id,
        )
        await self.lesson_repo.update(lesson)
        await self.calendar_queue.enqueue(tutor_id, lesson.id)
        await self.uow.commit()

        return lesson
