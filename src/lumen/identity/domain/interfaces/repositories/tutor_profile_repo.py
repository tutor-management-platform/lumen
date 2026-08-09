from abc import abstractmethod
from typing import Protocol

from lumen.identity.domain.entities import TutorProfile
from lumen.shared.domain.ids import UserId


class TutorProfileRepository(Protocol):
    @abstractmethod
    async def create(self, profile: TutorProfile) -> None: ...

    @abstractmethod
    async def update(self, profile: TutorProfile) -> None: ...

    @abstractmethod
    async def get_by_user_id(self, user_id: UserId) -> TutorProfile | None: ...
