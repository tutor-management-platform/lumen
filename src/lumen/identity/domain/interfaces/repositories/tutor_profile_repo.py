from abc import ABC, abstractmethod

from lumen.identity.domain.entities import TutorProfile
from lumen.shared.domain.ids import UserId


class ITutorProfileRepository(ABC):
    @abstractmethod
    async def save(self, profile: TutorProfile) -> None: ...

    @abstractmethod
    async def get_by_user_id(self, user_id: UserId) -> TutorProfile | None: ...
