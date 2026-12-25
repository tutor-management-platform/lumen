import logging
from datetime import timedelta
from pathlib import PurePosixPath
from typing import Self
from zoneinfo import ZoneInfo

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import ResourceNotFoundError, StorageUnavailableError
from lumen.core.storage import FileStorage
from lumen.core.usecase import UseCase
from lumen.identity.application.ports import PasswordHasher
from lumen.identity.domain.exceptions import IncorrectPasswordError, PasswordlessAccountError
from lumen.identity.domain.ports import TutorProfileRepository, UserRepository
from lumen.identity.domain.user import Role, TutorProfile, User
from lumen.shared.domain.ids import UserId
from lumen.shared.domain.mixins import utcnow
from lumen.shared.domain.value_objects import Email, LocaleCode, PhoneNumber

log = logging.getLogger(__name__)

RETENTION_PERIOD = timedelta(days=30)


class UpdateUserCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str | None = Field(default=None, min_length=1, max_length=150)
    phone_number: PhoneNumber | None = None
    bio: str | None = Field(default=None, max_length=1000)
    timezone: ZoneInfo | None = None
    locale: LocaleCode | None = None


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
    def of(cls, user: User) -> Self:
        return cls(
            id=user.id,
            full_name=user.full_name,
            email=user.email,
            photo_url=None,
            role=user.role,
        )


class GetCurrentUserUseCase:
    def __init__(self, user_repo: UserRepository) -> None:
        self.user_repo = user_repo

    async def __call__(self, user_id: UserId) -> User:
        user = await self.user_repo.get_by_id(user_id)
        if user is None:
            raise ResourceNotFoundError("User", user_id)
        return user


class GetTutorProfileUseCase:
    def __init__(self, profile_repo: TutorProfileRepository) -> None:
        self.profile_repo = profile_repo

    async def __call__(self, tutor_id: UserId) -> TutorProfile | None:
        return await self.profile_repo.get_by_user_id(tutor_id)


class GetUserProfileUseCase:
    def __init__(self, get_current_user: UseCase[[UserId], User], storage: FileStorage) -> None:
        self.get_current_user = get_current_user
        self.storage = storage

    async def __call__(self, user_id: UserId) -> UserProfile:
        user = await self.get_current_user(user_id)
        return UserProfile.of(user, await self._photo_url(user.avatar_key))

    async def _photo_url(self, avatar_key: str | None) -> str | None:
        if avatar_key is None:
            return None
        try:
            return await self.storage.generate_presigned_download_url(
                avatar_key, PurePosixPath(avatar_key).name, inline=True
            )
        except (ResourceNotFoundError, StorageUnavailableError):
            log.warning("Could not sign the avatar link: %s", avatar_key)
            return None


class UpdateUserUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        user_repo: UserRepository,
        get_user_profile: UseCase[[UserId], UserProfile],
    ) -> None:
        self.uow = uow
        self.user_repo = user_repo
        self.get_user_profile = get_user_profile

    async def __call__(self, user_id: UserId, command: UpdateUserCommand) -> UserProfile:
        user = await self.user_repo.get_by_id(user_id)
        if user is None:
            raise ResourceNotFoundError("User", user_id)

        sent = command.model_fields_set
        user.update_profile(
            full_name=command.full_name if command.full_name is not None else user.full_name,
            phone=command.phone_number if "phone_number" in sent else user.phone,
            bio=command.bio if "bio" in sent else user.bio,
            timezone=command.timezone if command.timezone is not None else user.timezone,
            locale=command.locale if command.locale is not None else user.locale,
        )
        await self.user_repo.update(user)
        await self.uow.commit()

        return await self.get_user_profile(user_id)


class ChangePasswordUseCase:
    def __init__(
        self, uow: UnitOfWork, user_repo: UserRepository, password_hasher: PasswordHasher
    ) -> None:
        self.uow = uow
        self.user_repo = user_repo
        self.password_hasher = password_hasher

    async def __call__(self, user_id: UserId, command: ChangePasswordCommand) -> None:
        user = await self.user_repo.get_by_id(user_id)
        if user is None:
            raise ResourceNotFoundError("User", user_id)

        if user.password_hash is None:
            raise PasswordlessAccountError("OAuth-only accounts cannot change password")

        if not await self.password_hasher.verify(command.current_password, user.password_hash):
            raise IncorrectPasswordError("Current password is incorrect")

        user.change_password(await self.password_hasher.hash(command.new_password))
        await self.user_repo.update(user)
        await self.uow.commit()


class DeactivateUserUseCase:
    def __init__(self, uow: UnitOfWork, user_repo: UserRepository) -> None:
        self.uow = uow
        self.user_repo = user_repo

    async def __call__(self, user_id: UserId) -> None:
        user = await self.user_repo.get_by_id(user_id)
        if user is None:
            raise ResourceNotFoundError("User", user_id)

        user.deactivate()
        await self.user_repo.update(user)
        await self.uow.commit()


class ReactivateUserUseCase:
    def __init__(self, uow: UnitOfWork, user_repo: UserRepository) -> None:
        self.uow = uow
        self.user_repo = user_repo

    async def __call__(self, user_id: UserId) -> None:
        user = await self.user_repo.get_by_id(user_id)
        if user is None:
            raise ResourceNotFoundError("User", user_id)

        user.reactivate()
        await self.user_repo.update(user)
        await self.uow.commit()


class PurgeDeactivatedUsersUseCase:
    def __init__(self, uow: UnitOfWork, user_repo: UserRepository, storage: FileStorage) -> None:
        self.uow = uow
        self.user_repo = user_repo
        self.storage = storage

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
