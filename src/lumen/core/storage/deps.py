from typing import Annotated

from fastapi import Depends, Request

from lumen.core.storage.file_storage import FileStorage


def get_file_storage(request: Request) -> FileStorage:
    storage: FileStorage = request.app.state.storage
    return storage


FileStorageDep = Annotated[FileStorage, Depends(get_file_storage)]
