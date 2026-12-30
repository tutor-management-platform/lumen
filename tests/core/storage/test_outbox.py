from datetime import timedelta
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
import sqlalchemy as sa
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from lumen.core.outbox import OutboxRelay, OutboxStatus, SqlAlchemyOutbox
from lumen.core.storage import FileStorage, ObjectInfo
from lumen.core.storage.outbox import DeleteStoredFile, DeleteStoredFolder, outbox_handlers
from lumen.shared.errors import StorageUnavailableError


@pytest.fixture
def make_relay(session):
    def make(storage: FileStorage) -> OutboxRelay:
        return OutboxRelay(
            async_sessionmaker(session.bind, expire_on_commit=False),
            outbox_handlers(storage),
            timedelta(minutes=5),
        )

    return make


@pytest.fixture
def enqueue(session):
    async def store(event: BaseModel) -> None:
        await SqlAlchemyOutbox(session).enqueue(uuid4(), event)
        await session.commit()

    return store


async def status(session: AsyncSession) -> str:
    return (await session.execute(sa.text("SELECT status FROM outbox"))).scalar_one()


# GIVEN two files in a folder and one file in a folder with a longer name
# WHEN the request to delete the first folder is processed
# THEN only the files of this folder are deleted
async def test_deletes_everything_in_a_folder(make_relay, enqueue, file_storage):
    for key in ("homeworks/1/a.pdf", "homeworks/1/submissions/2/b.pdf", "homeworks/10/c.pdf"):
        file_storage.stored[key] = ObjectInfo(key=key, size_bytes=1, content_type="application/pdf")
    await enqueue(DeleteStoredFolder(prefix="homeworks/1"))

    await make_relay(file_storage)()

    assert list(file_storage.stored) == ["homeworks/10/c.pdf"]


# GIVEN a storage that is down for the first attempt
# WHEN the outbox is processed, and then again when the retry is due
# THEN the message waits for the retry without a traceback in the log, and then the file is deleted
async def test_deletes_the_file_on_the_retry(make_relay, enqueue, session, caplog):
    storage = AsyncMock(spec=FileStorage)
    storage.delete_object.side_effect = [StorageUnavailableError("down"), None]
    relay = make_relay(storage)
    await enqueue(DeleteStoredFile(key="materials/a.pdf"))

    await relay()
    waiting = await status(session)
    await session.execute(sa.text("UPDATE outbox SET next_attempt_at = now()"))
    await session.commit()
    await relay()

    assert waiting == OutboxStatus.PENDING
    assert await status(session) == OutboxStatus.DONE
    assert storage.delete_object.await_count == 2
    assert "Traceback" not in caplog.text
