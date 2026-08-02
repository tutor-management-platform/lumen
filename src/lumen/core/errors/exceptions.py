class DomainError(Exception):
    """Base for errors raised by domain and application code."""


class ResourceNotFoundError(DomainError):
    def __init__(self, resource: str, identifier: object) -> None:
        super().__init__(f"{resource} not found: {identifier}")


class ResourceAlreadyExistsError(DomainError):
    def __init__(self, resource: str, identifier: object) -> None:
        super().__init__(f"{resource} already exists: {identifier}")


class InvalidStateError(DomainError):
    """An operation is not allowed while the entity is in its current state.

    Replaces the IllegalStateException guard clauses of the Java entities and
    keeps their 409 mapping.
    """


class AccessDeniedError(DomainError):
    """The caller is authenticated but not allowed to touch this resource."""
