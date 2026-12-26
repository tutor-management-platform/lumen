import logging
from dataclasses import dataclass

from lumen.core.db.uow import UnitOfWork
from lumen.identity.application.integrations import GetProviderAccessTokenUseCase
from lumen.scheduling.application.ports import Meeting, MeetingProvider
from lumen.scheduling.domain.lesson import MeetingPlatform
from lumen.shared.domain.ids import UserId
from lumen.shared.errors import ExternalServiceError, InvalidStateError

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class CreateMeetingUseCase:
    uow: UnitOfWork
    get_access_token: GetProviderAccessTokenUseCase
    meeting_provider: MeetingProvider
    platform: MeetingPlatform

    @property
    def name(self) -> str:
        return self.platform.replace("_", " ").title()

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
