from lumen.core.errors import ResourceNotFoundError
from lumen.core.storage import FileStorage, PresignedUpload
from lumen.identity.application.dto.avatar import ReserveAvatarUploadCommand
from lumen.identity.domain.entities.user import AVATAR_EXTENSIONS, avatar_mime_type
from lumen.identity.domain.interfaces.repositories import UserRepository
from lumen.shared.domain.ids import UserId


class ReserveAvatarUploadUseCase:
    def __init__(self, user_repo: UserRepository, storage: FileStorage) -> None:
        self.user_repo = user_repo
        self.storage = storage

    async def __call__(
        self, user_id: UserId, command: ReserveAvatarUploadCommand
    ) -> PresignedUpload:
        mime_type = avatar_mime_type(command.mime_type, command.file_size_bytes)

        user = await self.user_repo.get_by_id(user_id)
        if user is None:
            raise ResourceNotFoundError("User", user_id)

        return await self.storage.generate_presigned_upload_url(
            user.avatar_prefix,
            f"avatar{AVATAR_EXTENSIONS[mime_type]}",
            mime_type,
            command.file_size_bytes,
        )
