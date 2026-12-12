import logging

from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import ExternalServiceError, InvalidStateError
from lumen.core.usecase import UseCase
from lumen.scheduling.application.meeting import Meeting, MeetingProvider
from lumen.scheduling.domain.entities import MeetingPlatform
from lumen.shared.domain.ids import UserId

log = logging.getLogger(__name__)


class CreateMeetingUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        get_access_token: UseCase[[UserId], str | None],
        meeting_provider: MeetingProvider,
        platform: MeetingPlatform,
    ) -> None:
        self.uow = uow
        self.get_access_token = get_access_token
        self.meeting_provider = meeting_provider
        self.name = platform.replace("_", " ").title()

    async def __call__(self, tutor_id: UserId) -> Meeting:
        try:
            access_token = await self.get_access_token(tutor_id)
            await self.uow.commit()
            if access_token is None:
                raise InvalidStateError(f"{self.name} is not connected")
            return await self.meeting_provider.create_meeting(access_token)
        except ExternalServiceError as error:
            log.warning("Tutor %s could not create a %s link: %s", tutor_id, self.name, error)
            raise ExternalServiceError(f"{self.name} could not create a link") from error
