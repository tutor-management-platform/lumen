from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


class DomainError(Exception):
    pass


class ResourceNotFoundError(DomainError):
    def __init__(self, resource: str, identifier: object) -> None:
        super().__init__(f"{resource} not found: {identifier}")


class ResourceAlreadyExistsError(DomainError):
    def __init__(self, resource: str, identifier: object) -> None:
        super().__init__(f"{resource} already exists: {identifier}")
        self.resource = resource


class ResourceConflictError(DomainError):
    def __init__(self, message: str, conflicting_id: UUID) -> None:
        super().__init__(message)
        self.conflicting_id = conflicting_id


@dataclass(frozen=True, slots=True)
class ScheduleConflict:
    scheduled_start: datetime
    conflicting_id: UUID


class ScheduleConflictError(DomainError):
    def __init__(self, conflicts: Sequence[ScheduleConflict]) -> None:
        super().__init__(f"Dates taken by other lessons: {len(conflicts)}")
        self.conflicts = conflicts


class InvalidInputError(DomainError):
    pass


class InvalidStateError(DomainError):
    pass


class AuthenticationError(DomainError):
    pass


class AccessDeniedError(DomainError):
    pass


class StorageUnavailableError(DomainError):
    pass


class ExternalServiceError(DomainError):
    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class InvalidGrantError(ExternalServiceError):
    pass
