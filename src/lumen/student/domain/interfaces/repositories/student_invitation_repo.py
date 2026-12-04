from abc import abstractmethod
from typing import Protocol

from lumen.shared.domain.ids import StudentInvitationId, UserId
from lumen.student.domain.entities import StudentInvitation
from lumen.student.domain.enums import InvitationStatus


class StudentInvitationRepository(Protocol):
    @abstractmethod
    async def create(self, invitation: StudentInvitation) -> None: ...

    @abstractmethod
    async def update(self, invitation: StudentInvitation) -> None: ...

    @abstractmethod
    async def get_by_id(self, invitation_id: StudentInvitationId) -> StudentInvitation | None: ...

    @abstractmethod
    async def get_by_token_hash(self, token_hash: str) -> StudentInvitation | None: ...

    @abstractmethod
    async def get_pending(self, tutor_id: UserId, email: str) -> StudentInvitation | None: ...

    @abstractmethod
    async def list_by_tutor(
        self, tutor_id: UserId, status: InvitationStatus | None, limit: int, offset: int
    ) -> list[StudentInvitation]: ...

    @abstractmethod
    async def count_by_tutor(self, tutor_id: UserId, status: InvitationStatus | None) -> int: ...
