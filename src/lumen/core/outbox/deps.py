from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.core.db.session import get_session
from lumen.core.outbox.outbox import Outbox
from lumen.core.outbox.repository import SqlAlchemyOutbox


def get_outbox(session: Annotated[AsyncSession, Depends(get_session)]) -> Outbox:
    return SqlAlchemyOutbox(session)


OutboxDep = Annotated[Outbox, Depends(get_outbox)]
