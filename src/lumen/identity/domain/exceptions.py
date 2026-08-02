from lumen.core.errors import AuthenticationError


class InvalidCredentialsError(AuthenticationError):
    pass


class UserDeactivatedError(AuthenticationError):
    pass


class TokenRevokedError(AuthenticationError):
    pass
