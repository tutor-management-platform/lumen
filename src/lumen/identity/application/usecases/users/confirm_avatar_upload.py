import logging
import re

from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import (
    InvalidInputError,
    InvalidStateError,
    ResourceNotFoundError,
    StorageUnavailableError,
)
from lumen.core.storage import FileStorage
from lumen.core.usecase import UseCase
from lumen.identity.application.dto.avatar import ConfirmAvatarUploadCommand
from lumen.identity.application.dto.user import UserProfile
from lumen.identity.domain.entities.user import avatar_mime_type
from lumen.identity.domain.interfaces.repositories import UserRepository
from lumen.shared.domain.ids import UserId

log = logging.getLogger(__name__)

_OWN_UPLOAD = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}(\.[a-z0-9]{1,10})?")


class ConfirmAvatarUploadUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        user_repo: UserRepository,
        storage: FileStorage,
        get_user_profile: UseCase[[UserId], UserProfile],
    ) -> None:
        self.uow = uow
        self.user_repo = user_repo
        self.storage = storage
        self.get_user_profile = get_user_profile

    async def __call__(self, user_id: UserId, command: ConfirmAvatarUploadCommand) -> UserProfile:
        user = await self.user_repo.get_by_id(user_id)
        if user is None:
            raise ResourceNotFoundError("User", user_id)

        prefix, _, name = command.key.rpartition("/")
        if prefix != user.avatar_prefix or not _OWN_UPLOAD.fullmatch(name):
            raise InvalidInputError("The key is not an avatar upload reserved for this user")

        try:
            stored = await self.storage.get_object_info(command.key)
        except ResourceNotFoundError as error:
            raise InvalidStateError("The avatar has not been uploaded yet") from error

        try:
            avatar_mime_type(stored.content_type, stored.size_bytes)
        except InvalidInputError:
            await self._discard(command.key)
            raise

        previous = user.change_avatar(command.key)
        await self.user_repo.update(user)
        await self.uow.commit()

        if previous is not None and previous != command.key:
            await self._discard(previous)

        return await self.get_user_profile(user_id)

    async def _discard(self, key: str) -> None:
        try:
            await self.storage.delete_object(key)
        except StorageUnavailableError:
            log.warning("Left an unreferenced avatar in storage: %s", key)
