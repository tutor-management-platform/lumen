import traceback

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import DBAPIError

from lumen.core.db.session import get_engine

ACCOUNT = "CREATE TEMP TABLE account (email text UNIQUE, password text NOT NULL, age int)"
INSERT = sa.text("INSERT INTO account VALUES (:email, :password, :age)")
ROW = {"email": "anna@example.com", "password": "argon2-hash", "age": 30}


# GIVEN a table with one account
# WHEN an insert into it breaks a constraint or has a value of a wrong type
# THEN the traceback names the reason and has none of the values
@pytest.mark.usefixtures("client")
@pytest.mark.parametrize(
    ("values", "reason"),
    [
        ({}, 'violates unique constraint "account_email_key"'),
        ({"email": "other@example.com", "password": None}, 'null value in column "password"'),
        ({"email": 7}, "DataError: invalid value"),
    ],
)
async def test_a_database_error_does_not_show_the_values(values, reason):
    async with get_engine().connect() as connection:
        await connection.execute(sa.text(ACCOUNT))
        await connection.execute(INSERT, ROW)
        with pytest.raises(DBAPIError) as caught:
            await connection.execute(INSERT, ROW | values)

    text = "".join(traceback.format_exception(caught.value))
    assert reason in text
    assert "INSERT INTO account" in text
    assert "example.com" not in text
    assert "argon2-hash" not in text
    assert "argument $1: 7" not in text
