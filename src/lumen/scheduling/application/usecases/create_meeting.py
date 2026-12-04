import logging

from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import ExternalServiceError, InvalidStateError
from lumen.core.usecase import UseCase
from lumen.scheduling.application.meeting import Meeting, MeetingProvider
from lumen.shared.domain.ids import UserId

log = logging.getLogger(__name__)


class CreateMeetingUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        get_google_access_token: UseCase[[UserId], str | None],
        meeting_provider: MeetingProvider,
    ) -> None:
        self.uow = uow
        self.get_google_access_token = get_google_access_token
        self.meeting_provider = meeting_provider

    async def __call__(self, tutor_id: UserId) -> Meeting:
        try:
            access_token = await self.get_google_access_token(tutor_id)
            await self.uow.commit()
            if access_token is None:
                raise InvalidStateError("Google Meet is not connected")
            return await self.meeting_provider.create_meeting(access_token)
        except ExternalServiceError as error:
            log.warning("Tutor %s could not create a Google Meet link: %s", tutor_id, error)
            raise ExternalServiceError("Google Meet could not create a link") from error
