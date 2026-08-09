from lumen.core.db.uow import UnitOfWork
from lumen.core.usecase import UseCase
from lumen.identity.application.dto.auth import LoginCommand, TokenPair
from lumen.identity.domain.entities import User
from lumen.identity.domain.exceptions import InvalidCredentialsError, UserDeactivatedError
from lumen.identity.domain.interfaces.repositories import UserRepository
from lumen.identity.domain.interfaces.security import PasswordHasher, TokenService


class LoginUserUseCase(UseCase):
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

    async def execute(self, command: LoginCommand) -> TokenPair:
        user: User | None = await self.user_repo.get_by_email(command.email)

        if not await self._password_accepted(user, command.password):
            raise InvalidCredentialsError("Invalid email or password")

        if user is None:
            raise InvalidCredentialsError("Invalid email or password")

        if not user.is_active:
            raise UserDeactivatedError("Account is deactivated")

        user.record_login()
        await self.user_repo.update(user)
        await self.uow.commit()

        return TokenPair(
            access_token=self.token_service.create_access_token(user.id, user.email, user.role),
            refresh_token=self.token_service.create_refresh_token(user.id),
        )

    async def _password_accepted(self, user: User | None, password: str) -> bool:
        if user is None or user.password_hash is None:
            await self.password_hasher.spend_verify_time(password)
            return False
        return await self.password_hasher.verify(password, user.password_hash)
