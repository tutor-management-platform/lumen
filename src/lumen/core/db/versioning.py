from typing import Any

from sqlalchemy import Integer, text, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, class_mapper, mapped_column

from lumen.core.errors import DataChangedError
from lumen.shared.domain.mixins import VersionMixin


class VersionColumn:
    version: Mapped[int] = mapped_column(Integer, server_default=text("1"))


async def update_versioned(
    session: AsyncSession, model: type[VersionColumn], entity: VersionMixin, values: dict[str, Any]
) -> None:
    [key] = class_mapper(model).local_table.primary_key
    version = await session.scalar(
        update(model)
        .where(key == values.pop(key.name), model.version == entity.version)
        .values(values | {"version": entity.version + 1})
        .returning(model.version)
        .execution_options(synchronize_session="fetch")
    )
    if version is None:
        raise DataChangedError
    entity.version = version
