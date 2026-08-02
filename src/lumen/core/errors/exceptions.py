class DomainError(Exception):
    """Base for errors raised by domain and application code."""


class ResourceNotFoundError(DomainError):
    def __init__(self, resource: str, identifier: object) -> None:
        super().__init__(f"{resource} not found: {identifier}")


class ResourceAlreadyExistsError(DomainError):
    def __init__(self, resource: str, identifier: object) -> None:
        super().__init__(f"{resource} already exists: {identifier}")


class InvalidStateError(DomainError):
    pass


class AccessDeniedError(DomainError):
    pass
