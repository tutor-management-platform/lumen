import logging
from dataclasses import dataclass
from datetime import timedelta
from pathlib import PurePosixPath
from typing import Self
from zoneinfo import ZoneInfo

from pydantic import MISSING, AwareDatetime, BaseModel, ConfigDict, Field

from lumen.core.db.uow import UnitOfWork
from lumen.core.storage import FileStorage
from lumen.identity.application.auth import TokenPair
from lumen.identity.application.ports import PasswordHasher, TokenService
from lumen.identity.domain.exceptions import (
    IncorrectPasswordError,
    PasswordlessAccountError,
    UserDeactivatedError,
)
from lumen.identity.domain.ports import TutorProfileRepository, UserRepository
from lumen.identity.domain.user import Role, TutorProfile, User
from lumen.shared.domain.ids import UserId
from lumen.shared.domain.mixins import utcnow
from lumen.shared.domain.value_objects import Email, LocaleCode, PhoneNumber
from lumen.shared.errors import ResourceNotFoundError, StorageUnavailableError

log = logging.getLogger(__name__)

RETENTION_PERIOD = timedelta(days=30)


class UpdateUserCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str | MISSING = Field(default=MISSING, min_length=1, max_length=150)
    phone_number: PhoneNumber | MISSING | None = MISSING
    bio: str | MISSING | None = Field(default=MISSING, max_length=1000)
    timezone: ZoneInfo | MISSING = MISSING
    locale: LocaleCode | MISSING = MISSING


class ChangePasswordCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_password: str = Field(min_length=1)
    new_password: str = Field(min_length=8, max_length=128)


class UserProfile(BaseModel):
    id: UserId
    email: Email
    full_name: str
    phone: PhoneNumber | None
    photo_url: str | None
    bio: str | None
    role: Role
    timezone: ZoneInfo
    locale: LocaleCode
    is_active: bool
    has_password: bool
    created_at: AwareDatetime

    @classmethod
    def of(cls, user: User, photo_url: str | None) -> Self:
        return cls(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            phone=user.phone,
            photo_url=photo_url,
            bio=user.bio,
            role=user.role,
            timezone=user.timezone,
            locale=user.locale,
            is_active=user.is_active,
            has_password=user.has_password,
            created_at=user.created_at,
        )


class UserSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UserId
    full_name: str
    email: Email
    photo_url: str | None = None
    role: Role

    @classmethod
    def of(cls, user: User, photo_url: str | None = None) -> Self:
        return cls(
            id=user.id,
            full_name=user.full_name,
            email=user.email,
            photo_url=photo_url,
            role=user.role,
        )


async def sign_photo_url(
    storage: FileStorage, avatar_key: str | None, *, check_exists: bool = True
) -> str | None:
    if avatar_key is None:
        return None
    try:
        return await storage.generate_presigned_download_url(
            avatar_key, PurePosixPath(avatar_key).name, inline=True, check_exists=check_exists
        )
    except (ResourceNotFoundError, StorageUnavailableError):
        log.warning("Could not sign the avatar link: %s", avatar_key)
        return None


@dataclass(frozen=True, slots=True)
class GetUserSummaryUseCase:
    user_repo: UserRepository

    async def __call__(self, user_id: UserId) -> UserSummary | None:
        user = await self.user_repo.get_by_id(user_id)
        return UserSummary.of(user) if user else None


@dataclass(frozen=True, slots=True)
class GetUserSummaryByEmailUseCase:
    user_repo: UserRepository

    async def __call__(self, email: Email) -> UserSummary | None:
        user = await self.user_repo.get_by_email(email)
        return UserSummary.of(user) if user else None


@dataclass(frozen=True, slots=True)
class GetCurrentUserUseCase:
    user_repo: UserRepository

    async def __call__(self, user_id: UserId) -> User:
        user = await self.user_repo.get_by_id(user_id)
        if user is None:
            raise ResourceNotFoundError("User", user_id)
        return user


@dataclass(frozen=True, slots=True)
class GetUserSummariesUseCase:
    user_repo: UserRepository
    storage: FileStorage

    async def __call__(self, user_ids: list[UserId]) -> list[UserSummary]:
        return [
            UserSummary.of(
                user, await sign_photo_url(self.storage, user.avatar_key, check_exists=False)
            )
            for user in await self.user_repo.get_by_ids(user_ids)
        ]


@dataclass(frozen=True, slots=True)
class GetTutorProfileUseCase:
    profile_repo: TutorProfileRepository

    async def __call__(self, tutor_id: UserId) -> TutorProfile | None:
        return await self.profile_repo.get_by_user_id(tutor_id)


@dataclass(frozen=True, slots=True)
class GetUserProfileUseCase:
    get_current_user: GetCurrentUserUseCase
    storage: FileStorage

    async def __call__(self, user_id: UserId) -> UserProfile:
        user = await self.get_current_user(user_id)
        return UserProfile.of(user, await sign_photo_url(self.storage, user.avatar_key))


@dataclass(frozen=True, slots=True)
class UpdateUserUseCase:
    uow: UnitOfWork
    user_repo: UserRepository
    get_user_profile: GetUserProfileUseCase

    async def __call__(self, user_id: UserId, command: UpdateUserCommand) -> UserProfile:
        user = await self.user_repo.get_by_id(user_id)
        if user is None:
            raise ResourceNotFoundError("User", user_id)

        user.update_profile(
            full_name=command.full_name if command.full_name is not MISSING else user.full_name,
            phone=command.phone_number if command.phone_number is not MISSING else user.phone,
            bio=command.bio if command.bio is not MISSING else user.bio,
            timezone=command.timezone if command.timezone is not MISSING else user.timezone,
            locale=command.locale if command.locale is not MISSING else user.locale,
        )
        await self.user_repo.update(user)
        await self.uow.commit()

        return await self.get_user_profile(user_id)


@dataclass(frozen=True, slots=True)
class ChangePasswordUseCase:
    uow: UnitOfWork
    user_repo: UserRepository
    password_hasher: PasswordHasher
    token_service: TokenService

    async def __call__(self, user_id: UserId, command: ChangePasswordCommand) -> TokenPair:
        user = await self.user_repo.get_for_update(user_id)
        if user is None:
            raise ResourceNotFoundError("User", user_id)

        if not user.is_active:
            raise UserDeactivatedError("Account is deactivated")

        if user.password_hash is None:
            raise PasswordlessAccountError("OAuth-only accounts cannot change password")

        if not await self.password_hasher.verify(command.current_password, user.password_hash):
            raise IncorrectPasswordError("Current password is incorrect")

        user.change_password(await self.password_hasher.hash(command.new_password))
        await self.user_repo.update(user)
        await self.uow.commit()

        return TokenPair(
            access_token=self.token_service.create_access_token(user.id, user.email, user.role),
            refresh_token=self.token_service.create_refresh_token(user.id, user.token_version),
        )


@dataclass(frozen=True, slots=True)
class DeactivateUserUseCase:
    uow: UnitOfWork
    user_repo: UserRepository

    async def __call__(self, user_id: UserId) -> None:
        user = await self.user_repo.get_by_id(user_id)
        if user is None:
            raise ResourceNotFoundError("User", user_id)

        user.deactivate()
        await self.user_repo.update(user)
        await self.uow.commit()


@dataclass(frozen=True, slots=True)
class ReactivateUserUseCase:
    uow: UnitOfWork
    user_repo: UserRepository

    async def __call__(self, user_id: UserId) -> None:
        user = await self.user_repo.get_by_id(user_id)
        if user is None:
            raise ResourceNotFoundError("User", user_id)

        user.reactivate()
        await self.user_repo.update(user)
        await self.uow.commit()


@dataclass(frozen=True, slots=True)
class PurgeDeactivatedUsersUseCase:
    uow: UnitOfWork
    user_repo: UserRepository
    storage: FileStorage

    async def __call__(self) -> int:
        avatar_keys = await self.user_repo.delete_deactivated_before(utcnow() - RETENTION_PERIOD)
        await self.uow.commit()

        for key in avatar_keys:
            if key is None:
                continue
            try:
                await self.storage.delete_object(key)
            except StorageUnavailableError:
                log.warning("Left the avatar of a purged user in storage: %s", key)

        return len(avatar_keys)
