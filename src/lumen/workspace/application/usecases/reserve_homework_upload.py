from lumen.core.storage import FileStorage, PresignedUpload
from lumen.shared.domain.ids import HomeworkId, UserId
from lumen.workspace.application.dto import ReserveUploadCommand, upload_prefix
from lumen.workspace.application.usecases.get_owned_homework import GetOwnedHomeworkUseCase


class ReserveHomeworkUploadUseCase:
    def __init__(self, storage: FileStorage, get_owned_homework: GetOwnedHomeworkUseCase) -> None:
        self.storage = storage
        self.get_owned_homework = get_owned_homework

    async def __call__(
        self, tutor_id: UserId, homework_id: HomeworkId, command: ReserveUploadCommand
    ) -> PresignedUpload:
        await self.get_owned_homework(tutor_id, homework_id)
        return await self.storage.generate_presigned_upload_url(
            upload_prefix(homework_id),
            command.file_name,
            command.mime_type,
            command.file_size_bytes,
        )
