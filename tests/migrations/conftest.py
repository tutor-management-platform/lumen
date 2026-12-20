import pytest


@pytest.fixture(autouse=True)
def back_to_head(alembic):
    yield
    alembic("upgrade", "head")
