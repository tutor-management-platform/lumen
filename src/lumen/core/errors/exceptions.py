from uuid import UUID


class DomainError(Exception):
    pass


class ResourceNotFoundError(DomainError):
    def __init__(self, resource: str, identifier: object) -> None:
        super().__init__(f"{resource} not found: {identifier}")


class ResourceAlreadyExistsError(DomainError):
    def __init__(self, resource: str, identifier: object) -> None:
        super().__init__(f"{resource} already exists: {identifier}")


class ResourceConflictError(DomainError):
    def __init__(self, message: str, conflicting_id: UUID) -> None:
        super().__init__(message)
        self.conflicting_id = conflicting_id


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
    pass


class InvalidGrantError(ExternalServiceError):
    pass
