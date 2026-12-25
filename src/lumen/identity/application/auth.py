from pydantic import BaseModel, ConfigDict, Field

from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import ResourceAlreadyExistsError
from lumen.identity.application.ports import PasswordHasher, TokenService
from lumen.identity.domain.exceptions import (
    InvalidCredentialsError,
    TokenRevokedError,
    UserDeactivatedError,
)
from lumen.identity.domain.ports import TutorProfileRepository, UserRepository
from lumen.identity.domain.user import Role, TutorProfile, User
from lumen.shared.domain.value_objects import Email


class RegisterUserCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: Email
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=1, max_length=150)
    role: Role


class LoginCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: Email
    password: str = Field(min_length=1)


class RefreshTokenCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    refresh_token: str = Field(min_length=1)


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str


class RegisterUserUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        user_repo: UserRepository,
        tutor_profile_repo: TutorProfileRepository,
        password_hasher: PasswordHasher,
    ) -> None:
        self.uow = uow
        self.user_repo = user_repo
        self.tutor_profile_repo = tutor_profile_repo
        self.password_hasher = password_hasher

    async def __call__(self, command: RegisterUserCommand) -> User:
        if await self.user_repo.exists_by_email(command.email):
            raise ResourceAlreadyExistsError("User", command.email)

        user = User(
            email=command.email,
            password_hash=await self.password_hasher.hash(command.password),
            full_name=command.full_name,
            role=command.role,
        )
        await self.user_repo.create(user)

        if user.role is Role.TUTOR:
            await self.tutor_profile_repo.create(TutorProfile(user_id=user.id))

        await self.uow.commit()

        return user


class LoginUserUseCase:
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

    async def __call__(self, command: LoginCommand) -> TokenPair:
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
            refresh_token=self.token_service.create_refresh_token(user.id, user.token_version),
        )

    async def _password_accepted(self, user: User | None, password: str) -> bool:
        if user is None or user.password_hash is None:
            await self.password_hasher.spend_verify_time(password)
            return False
        return await self.password_hasher.verify(password, user.password_hash)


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
