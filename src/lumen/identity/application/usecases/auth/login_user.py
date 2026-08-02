from lumen.identity.application.dto.auth import LoginCommand, TokenPair
from lumen.identity.application.usecases.base import UseCase
from lumen.identity.domain.entities import User
from lumen.identity.domain.exceptions import InvalidCredentialsError, UserDeactivatedError
from lumen.identity.domain.interfaces.repositories import IUserRepository
from lumen.identity.domain.interfaces.security import IPasswordHasher, ITokenService


class LoginUserUseCase(UseCase):
    def __init__(
        self,
        user_repo: IUserRepository,
        password_hasher: IPasswordHasher,
        token_service: ITokenService,
    ) -> None:
        self.user_repo = user_repo
        self.password_hasher = password_hasher
        self.token_service = token_service

    async def execute(self, command: LoginCommand) -> TokenPair:
        user = await self.user_repo.get_by_email(command.email)

        if not self._password_accepted(user, command.password):
            raise InvalidCredentialsError("Invalid email or password")

        if user is None:
            raise InvalidCredentialsError("Invalid email or password")

        if not user.is_active:
            raise UserDeactivatedError("Account is deactivated")

        user.record_login()
        await self.user_repo.save(user)

        return TokenPair(
            access_token=self.token_service.create_access_token(user.id, user.email, user.role),
            refresh_token=self.token_service.create_refresh_token(user.id, user.token_version),
        )

    def _password_accepted(self, user: User | None, password: str) -> bool:
        if user is None or user.password_hash is None:
            self._spend_the_same_time_as_a_real_check(password)
            return False
        return self.password_hasher.verify(password, user.password_hash)

    def _spend_the_same_time_as_a_real_check(self, password: str) -> None:
        self.password_hasher.hash(password)
