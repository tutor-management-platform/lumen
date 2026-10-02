import logging

from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import ExternalServiceError
from lumen.core.usecase import UseCase
from lumen.scheduling.application.dto import CreateLessonCommand
from lumen.scheduling.application.meeting import MeetingProvider
from lumen.scheduling.domain.entities import Lesson
from lumen.scheduling.domain.interfaces.repositories import LessonRepository
from lumen.shared.domain.ids import UserId, WorkspaceId
from lumen.workspace.domain.entities import Workspace

log = logging.getLogger(__name__)


class CreateLessonUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        lesson_repo: LessonRepository,
        get_workspace: UseCase[[UserId, WorkspaceId], Workspace],
        get_google_access_token: UseCase[[UserId], str | None],
        meeting_provider: MeetingProvider,
    ) -> None:
        self.uow = uow
        self.lesson_repo = lesson_repo
        self.get_workspace = get_workspace
        self.get_google_access_token = get_google_access_token
        self.meeting_provider = meeting_provider

    async def __call__(self, tutor_id: UserId, command: CreateLessonCommand) -> Lesson:
        price = command.price
        if command.workspace_id is not None:
            workspace = await self.get_workspace(tutor_id, command.workspace_id)
            price = price or workspace.lesson_price

        lesson = Lesson(
            tutor_id=tutor_id,
            workspace_id=command.workspace_id,
            title=command.title,
            description=command.description,
            meeting_url=command.meeting_url,
            scheduled_start=command.scheduled_start,
            duration_minutes=command.duration_minutes,
            price=price,
        )
        if not lesson.meeting_url:
            await self._attach_meeting(lesson)

        await self.lesson_repo.create(lesson)
        await self.uow.commit()

        return lesson

    async def _attach_meeting(self, lesson: Lesson) -> None:
        try:
            access_token = await self.get_google_access_token(lesson.tutor_id)
            if access_token is None:
                return
            meeting = await self.meeting_provider.create_meeting(access_token)
        except ExternalServiceError as error:
            log.warning("Lesson %s was created without a Google Meet link: %s", lesson.id, error)
            return
        except Exception:
            log.exception("Lesson %s was created without a Google Meet link", lesson.id)
            return

        lesson.meeting_url = meeting.url
        lesson.google_meet_space = meeting.space_name
