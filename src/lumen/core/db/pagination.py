from collections.abc import Callable

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.shared.pagination import Page, PageRequest


async def fetch_page[M, T](
    session: AsyncSession, query: Select[tuple[M]], page: PageRequest, to_domain: Callable[[M], T]
) -> Page[T]:
    total = await session.scalar(select(func.count()).select_from(query.order_by(None).subquery()))
    models = await session.scalars(query.limit(page.limit).offset(page.offset))
    return Page(items=[to_domain(model) for model in models], total=total or 0)
