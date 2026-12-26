import pytest
from sqlalchemy import false, func, select

from lumen.core.db.pagination import fetch_page
from lumen.shared.pagination import Page, PageRequest

number = func.generate_series(1, 5).column_valued("number")
NEWEST_FIRST = select(number).order_by(number.desc())


# GIVEN a list of five rows
# WHEN a page of two is read at the start, at the end or past the end
# THEN the page has its own rows, and the total is always five
@pytest.mark.parametrize(
    ("page", "items"),
    [(0, ["5", "4"]), (2, ["1"]), (3, [])],
    ids=["full", "short-last", "past-the-end"],
)
async def test_returns_the_page_with_the_total_of_the_whole_list(session, page, items):
    found = await fetch_page(session, NEWEST_FIRST, PageRequest(page=page, size=2), str)

    assert found == Page(items=items, total=5)


# GIVEN a query with a condition that two of the five rows match
# WHEN a page of one is read
# THEN the total counts only the two matching rows
async def test_counts_only_what_the_query_selects(session):
    found = await fetch_page(
        session, NEWEST_FIRST.where(number > 3), PageRequest(page=0, size=1), str
    )

    assert found == Page(items=["5"], total=2)


# GIVEN a query that matches no rows
# WHEN a page is read
# THEN the page is empty, and the total is zero
async def test_returns_an_empty_page_when_nothing_matches(session):
    found = await fetch_page(session, NEWEST_FIRST.where(false()), PageRequest(page=0, size=2), str)

    assert found == Page(items=[], total=0)
