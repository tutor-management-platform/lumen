from pydantic import BaseModel

from lumen.core.db.uow import UnitOfWork
from lumen.core.outbox import OutboxHandler, OutboxMessage
from lumen.core.storage.file_storage import FileStorage


class DeleteStoredFile(BaseModel):
    key: str


class DeleteStoredFolder(BaseModel):
    prefix: str


def outbox_handlers(storage: FileStorage) -> dict[str, OutboxHandler]:
    async def delete_stored_file(uow: UnitOfWork, message: OutboxMessage) -> None:
        await storage.delete_object(DeleteStoredFile.model_validate(message.payload).key)

    async def delete_stored_folder(uow: UnitOfWork, message: OutboxMessage) -> None:
        prefix = DeleteStoredFolder.model_validate(message.payload).prefix
        for key in await storage.list_object_keys(prefix):
            await storage.delete_object(key)

    return {
        DeleteStoredFile.__name__: delete_stored_file,
        DeleteStoredFolder.__name__: delete_stored_folder,
    }
