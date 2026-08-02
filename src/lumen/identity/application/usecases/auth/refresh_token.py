from lumen.identity.application.dto.auth import RefreshTokenCommand, TokenPair
from lumen.identity.application.usecases.base import UseCase
from lumen.identity.domain.exceptions import TokenRevokedError, UserDeactivatedError
from lumen.identity.domain.interfaces.repositories import IUserRepository
from lumen.identity.domain.interfaces.security import ITokenService


class RefreshTokenUseCase(UseCase):
    def __init__(self, user_repo: IUserRepository, token_service: ITokenService) -> None:
        self.user_repo = user_repo
        self.token_service = token_service

    async def execute(self, command: RefreshTokenCommand) -> TokenPair:
        claims = self.token_service.decode_refresh_token(command.refresh_token)

        user = await self.user_repo.get_by_id(claims.user_id)
        if user is None:
            raise TokenRevokedError("Token has been revoked")

        if not user.is_active:
            raise UserDeactivatedError("Account is deactivated")

        if claims.token_version != user.token_version:
            raise TokenRevokedError("Token has been revoked")

        return TokenPair(
            access_token=self.token_service.create_access_token(user.id, user.email, user.role),
            refresh_token=self.token_service.create_refresh_token(user.id, user.token_version),
        )
