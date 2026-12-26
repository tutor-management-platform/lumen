import sqlalchemy as sa

from lumen.core.db.base import Base

PREVIOUS_REVISION = "a8f3c61d2b97"
VERSIONED = {
    "user",
    "tutor_profile",
    "tutor_student",
    "student_invitation",
    "workspace",
    "workspace_student",
    "homework",
    "lesson",
    "material",
    "material_category",
}
ONE_ROW_IN_EACH_TABLE = """
WITH tutor AS (
    INSERT INTO "user" (email, full_name, role)
    VALUES ('tutor@lumen.io', 'Ada', 'TUTOR') RETURNING id
), profile AS (
    INSERT INTO tutor_profile (user_id) SELECT id FROM tutor
), roster AS (
    INSERT INTO tutor_student (tutor_id, student_id) SELECT id, id FROM tutor RETURNING id
), invitation AS (
    INSERT INTO student_invitation (tutor_id, email, token_hash, expires_at)
    SELECT id, 'anna@lumen.io', 'hash', now() FROM tutor
), room AS (
    INSERT INTO workspace (tutor_id, name) SELECT id, 'Math' FROM tutor RETURNING id
), membership AS (
    INSERT INTO workspace_student (workspace_id, tutor_student_id)
    SELECT room.id, roster.id FROM room, roster
), task AS (
    INSERT INTO homework (workspace_id, title, description) SELECT id, 'Essay', '' FROM room
), meeting AS (
    INSERT INTO lesson (tutor_id, scheduled_start, duration_minutes)
    SELECT id, now(), 60 FROM tutor
), category AS (
    INSERT INTO material_category (tutor_id, name) SELECT id, 'Grammar' FROM tutor
)
INSERT INTO material (tutor_id, title, file_name, mime_type, file_size_bytes, s3_object_key)
SELECT id, 'Tenses', 'tenses.pdf', 'application/pdf', 1024, 'materials/tenses.pdf' FROM tutor
"""


async def test_gives_every_existing_row_the_first_version(session, alembic):
    """GIVEN one row in each of the ten tables, stored before the migration
    WHEN the migration runs
    THEN each of the rows has version 1"""
    alembic("downgrade", PREVIOUS_REVISION)
    await session.execute(sa.text(ONE_ROW_IN_EACH_TABLE))
    await session.commit()

    alembic("upgrade", "head")

    for table in VERSIONED:
        rows = sa.select(sa.column("version")).select_from(sa.table(table))
        assert list(await session.scalars(rows)) == [1], table


async def test_the_database_and_the_models_have_the_column_in_the_same_tables(session):
    """GIVEN a database migrated to the newest revision
    WHEN the version columns of all its tables are read
    THEN exactly the ten tables have one, as in the models, never empty and 1 by default"""
    connection = await session.connection()

    stored = await connection.run_sync(lambda sync: sa.inspect(sync).get_multi_columns())

    versions = {
        table: (column["nullable"], column["default"])
        for (_, table), columns in stored.items()
        for column in columns
        if column["name"] == "version"
    }
    declared = {name for name, table in Base.metadata.tables.items() if "version" in table.columns}
    assert versions == dict.fromkeys(VERSIONED, (False, "1"))
    assert declared == VERSIONED
