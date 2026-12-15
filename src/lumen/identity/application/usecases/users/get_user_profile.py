import logging
from pathlib import PurePosixPath

from lumen.core.errors import ResourceNotFoundError, StorageUnavailableError
from lumen.core.storage import FileStorage
from lumen.core.usecase import UseCase
from lumen.identity.application.dto.user import UserProfile
from lumen.identity.domain.entities import User
from lumen.shared.domain.ids import UserId

log = logging.getLogger(__name__)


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
