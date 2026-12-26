from lumen.shared.errors import AuthenticationError, InvalidInputError, InvalidStateError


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


class RoleRequiredError(InvalidInputError):
    pass


class InvalidResetTokenError(InvalidInputError):
    pass


class OAuthAccountConflictError(InvalidStateError):
    pass
