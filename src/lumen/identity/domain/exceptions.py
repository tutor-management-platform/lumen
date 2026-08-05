from lumen.core.errors import AuthenticationError, InvalidInputError


class InvalidCredentialsError(AuthenticationError):
    pass


class UserDeactivatedError(AuthenticationError):
    pass


class TokenRevokedError(AuthenticationError):
    pass


class TokenExpiredError(AuthenticationError):
    pass


class IncorrectPasswordError(InvalidInputError):
    pass


class PasswordlessAccountError(InvalidInputError):
    pass
