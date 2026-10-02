from abc import abstractmethod
from typing import Protocol

from lumen.scheduling.application.meeting.common import Meeting


class MeetingProvider(Protocol):
    @abstractmethod
    async def create_meeting(self, access_token: str) -> Meeting: ...
