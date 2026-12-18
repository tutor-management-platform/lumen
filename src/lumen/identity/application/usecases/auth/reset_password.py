import logging

from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import AuthenticationError
from lumen.identity.application.dto.auth import ResetPasswordCommand
from lumen.identity.domain.exceptions import InvalidResetTokenError
from lumen.identity.domain.interfaces.repositories import UserRepository
from lumen.identity.domain.interfaces.security import (
    PasswordHasher,
    PasswordResetClaims,
    TokenService,
)

log = logging.getLogger(__name__)

INVALID_LINK = "The reset link is invalid or has expired"


class ResetPasswordUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        user_repo: UserRepository,
        password_hasher: PasswordHasher,
        token_service: TokenService,
    ) -> None:
        self.uow = uow
        self.user_repo = user_repo
        self.password_hasher = password_hasher
        self.token_service = token_service

    async def __call__(self, command: ResetPasswordCommand) -> None:
        claims = self._claims(command.token)

        user = await self.user_repo.get_for_update(claims.user_id)
        if user is None or not user.is_active or user.token_version != claims.token_version:
            raise InvalidResetTokenError(INVALID_LINK)

        user.reset_password(await self.password_hasher.hash(command.new_password))
        await self.user_repo.update(user)
        await self.uow.commit()
        log.info("password reset for user %s", user.id)

    def _claims(self, token: str) -> PasswordResetClaims:
        try:
            return self.token_service.decode_password_reset_token(token)
        except AuthenticationError as error:
            raise InvalidResetTokenError(INVALID_LINK) from error
