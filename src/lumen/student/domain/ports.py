from abc import abstractmethod
from typing import Protocol

from lumen.shared.domain.ids import StudentInvitationId, TutorStudentId, UserId
from lumen.student.domain.invitation import InvitationStatus, StudentInvitation
from lumen.student.domain.student import StudentStatus, TutorStudent


class TutorStudentRepository(Protocol):
    @abstractmethod
    async def create(self, tutor_student: TutorStudent) -> None: ...

    @abstractmethod
    async def update(self, tutor_student: TutorStudent) -> None: ...

    @abstractmethod
    async def get_by_id(self, tutor_student_id: TutorStudentId) -> TutorStudent | None: ...

    @abstractmethod
    async def get_for_tutor(
        self, tutor_id: UserId, tutor_student_id: TutorStudentId
    ) -> TutorStudent: ...

    @abstractmethod
    async def get_by_ids(self, tutor_student_ids: list[TutorStudentId]) -> list[TutorStudent]: ...

    @abstractmethod
    async def exists(self, *, tutor_id: UserId, student_id: UserId) -> bool: ...

    @abstractmethod
    async def list_by_tutor(
        self, tutor_id: UserId, status: StudentStatus | None, limit: int, offset: int
    ) -> list[TutorStudent]: ...

    @abstractmethod
    async def count_by_tutor(self, tutor_id: UserId, status: StudentStatus | None) -> int: ...

    @abstractmethod
    async def list_ids_by_student(
        self, student_id: UserId, status: StudentStatus | None
    ) -> list[TutorStudentId]: ...


class StudentInvitationRepository(Protocol):
    @abstractmethod
    async def create(self, invitation: StudentInvitation) -> None: ...

    @abstractmethod
    async def update(self, invitation: StudentInvitation) -> None: ...

    @abstractmethod
    async def get_by_id(self, invitation_id: StudentInvitationId) -> StudentInvitation | None: ...

    @abstractmethod
    async def get_for_tutor(
        self, tutor_id: UserId, invitation_id: StudentInvitationId
    ) -> StudentInvitation: ...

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
