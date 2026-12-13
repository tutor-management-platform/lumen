from lumen.identity.application.dto.auth import RefreshTokenCommand, TokenPair
from lumen.identity.domain.exceptions import TokenRevokedError, UserDeactivatedError
from lumen.identity.domain.interfaces.repositories import UserRepository
from lumen.identity.domain.interfaces.security import TokenService


class RefreshTokenUseCase:
    def __init__(self, user_repo: UserRepository, token_service: TokenService) -> None:
        self.user_repo = user_repo
        self.token_service = token_service

    async def __call__(self, command: RefreshTokenCommand) -> TokenPair:
        claims = self.token_service.decode_refresh_token(command.refresh_token)

        user = await self.user_repo.get_by_id(claims.user_id)
        if user is None or user.token_version != claims.token_version:
            raise TokenRevokedError("Token has been revoked")

        if not user.is_active:
            raise UserDeactivatedError("Account is deactivated")

        return TokenPair(
            access_token=self.token_service.create_access_token(user.id, user.email, user.role),
            refresh_token=self.token_service.create_refresh_token(user.id, user.token_version),
        )
