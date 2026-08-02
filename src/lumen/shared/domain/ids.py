"""Typed identifiers.

Every entity gets its own identifier type instead of a bare UUID, so that
passing a workspace id where a user id is expected is a type error rather than
a runtime surprise. Dataclass equality compares the exact class, so two
identifiers wrapping the same UUID are still unequal across types.
"""

from dataclasses import dataclass
from typing import Self
from uuid import UUID, uuid4


@dataclass(frozen=True, slots=True)
class UuidId:
    """Identifier that owns a freshly generated UUID."""

    value: UUID

    @classmethod
    def generate(cls) -> Self:
        return cls(uuid4())

    def __str__(self) -> str:
        return str(self.value)


@dataclass(frozen=True, slots=True)
class RoleId:
    """Identifier for a user acting in a specific role."""

    value: "UserId"

    @classmethod
    def of(cls, user_id: "UserId") -> Self:
        return cls(user_id)

    def to_uuid(self) -> UUID:
        return self.value.value

    def __str__(self) -> str:
        return str(self.value)


@dataclass(frozen=True, slots=True)
class UserId(UuidId):
    pass


@dataclass(frozen=True, slots=True)
class WorkspaceId(UuidId):
    pass


@dataclass(frozen=True, slots=True)
class TutorStudentId(UuidId):
    pass


@dataclass(frozen=True, slots=True)
class WorkspaceMembershipId(UuidId):
    pass


@dataclass(frozen=True, slots=True)
class TutorId(RoleId):
    pass


@dataclass(frozen=True, slots=True)
class StudentId(RoleId):
    pass
