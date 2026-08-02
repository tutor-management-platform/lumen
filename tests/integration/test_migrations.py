import sqlalchemy as sa
from sqlalchemy import create_engine

IDENTITY_TABLES = {"user", "tutor_profile"}


def _table_names(database_env: dict[str, str]) -> set[str]:
    url = sa.URL.create(
        drivername="postgresql+psycopg2",
        username=database_env["POSTGRES_USER"],
        password=database_env["POSTGRES_PASSWORD"],
        host=database_env["POSTGRES_HOST"],
        port=int(database_env["POSTGRES_PORT"]),
        database=database_env["POSTGRES_DB"],
    )
    engine = create_engine(url)
    try:
        return set(sa.inspect(engine).get_table_names())
    finally:
        engine.dispose()


class TestUpgrade:
    def test_creates_the_identity_tables(self, alembic, database_env):
        alembic("upgrade", "head")

        assert _table_names(database_env) >= IDENTITY_TABLES

    def test_downgrade_removes_them_again(self, alembic, database_env):
        alembic("upgrade", "head")
        alembic("downgrade", "base")

        assert not IDENTITY_TABLES & _table_names(database_env)

    def test_upgrade_is_repeatable_after_a_downgrade(self, alembic, database_env):
        alembic("upgrade", "head")
        alembic("downgrade", "base")
        alembic("upgrade", "head")

        assert _table_names(database_env) >= IDENTITY_TABLES
