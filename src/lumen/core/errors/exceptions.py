class DomainError(Exception):
    pass


class ResourceNotFoundError(DomainError):
    def __init__(self, resource: str, identifier: object) -> None:
        super().__init__(f"{resource} not found: {identifier}")


class ResourceAlreadyExistsError(DomainError):
    def __init__(self, resource: str, identifier: object) -> None:
        super().__init__(f"{resource} already exists: {identifier}")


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


class RateLimitExceededError(DomainError):
    def __init__(self, retry_after: int) -> None:
        super().__init__(f"Too many requests, retry in {retry_after} seconds")
        self.retry_after = retry_after
