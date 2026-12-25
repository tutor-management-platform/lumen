import pytest
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError

from lumen.identity.domain.user import Role, User
from lumen.identity.infrastructure.models import OAuthConnectionModel
from lumen.identity.infrastructure.repositories import SqlAlchemyUserRepository

PREVIOUS_REVISION = "d4e8f1a2b3c4"


async def create_tutor(session, email: str) -> User:
    tutor = User(email=email, password_hash="hashed", full_name="Ada", role=Role.TUTOR)
    await SqlAlchemyUserRepository(session).create(tutor)
    await session.commit()
    return tutor


async def connect(session, user: User, provider: str, account: str) -> None:
    await session.execute(
        sa.text(
            "INSERT INTO oauth_connection (user_id, provider, provider_user_id, "
            "provider_account_email, access_token_encrypted) "
            "VALUES (:user, :provider, :account, :email, 'stored-token')"
        ),
        {
            "user": user.id,
            "provider": provider,
            "account": account,
            "email": f"{account}@gmail.com",
        },
    )
    await session.commit()


async def stored_accounts(session) -> list[str]:
    return list(
        await session.scalars(
            sa.text("SELECT provider_user_id FROM oauth_connection ORDER BY provider_user_id")
        )
    )


async def test_stops_when_users_have_several_connections_of_one_provider(session, alembic):
    """GIVEN one user with two Google and two Zoom accounts and another with two Google accounts
    WHEN the migration runs
    THEN it fails, reports two users without any account data and keeps all six connections"""
    ada = await create_tutor(session, "ada@lumen.io")
    eve = await create_tutor(session, "eve@lumen.io")
    alembic("downgrade", PREVIOUS_REVISION)
    await connect(session, ada, "GOOGLE", "account-1")
    await connect(session, ada, "GOOGLE", "account-2")
    await connect(session, ada, "ZOOM", "account-3")
    await connect(session, ada, "ZOOM", "account-4")
    await connect(session, eve, "GOOGLE", "account-5")
    await connect(session, eve, "GOOGLE", "account-6")

    result = alembic("upgrade", "head", check=False)

    assert result.returncode != 0
    assert "2 users have more than one connection to the same provider" in result.stderr
    assert "run the migration again" in result.stderr
    for private in (
        "@lumen.io",
        "@gmail.com",
        "account-",
        "stored-token",
        str(ada.id),
        str(eve.id),
    ):
        assert private not in result.stdout + result.stderr
    assert await stored_accounts(session) == [f"account-{number}" for number in range(1, 7)]


async def test_keeps_one_connection_per_provider_and_refuses_the_next(session, alembic):
    """GIVEN a user with Google and Zoom and another user with Google
    WHEN the migration runs
    THEN all three connections stay and a second Google account of the first user is refused"""
    ada = await create_tutor(session, "ada@lumen.io")
    eve = await create_tutor(session, "eve@lumen.io")
    alembic("downgrade", PREVIOUS_REVISION)
    await connect(session, ada, "GOOGLE", "account-1")
    await connect(session, ada, "ZOOM", "account-2")
    await connect(session, eve, "GOOGLE", "account-3")

    alembic("upgrade", "head")

    assert await stored_accounts(session) == ["account-1", "account-2", "account-3"]
    with pytest.raises(IntegrityError, match="uq_oauth_connection_user_id_provider"):
        await connect(session, ada, "GOOGLE", "account-4")


async def test_creates_the_unique_constraints_the_model_declares(session):
    """GIVEN a database migrated to the newest revision
    WHEN the unique constraints of the connection table are read
    THEN their names and columns are the ones of the model"""
    connection = await session.connection()

    stored = await connection.run_sync(
        lambda sync: sa.inspect(sync).get_unique_constraints("oauth_connection")
    )

    declared = {
        constraint.name: constraint.columns.keys()
        for constraint in OAuthConnectionModel.__table__.constraints
        if isinstance(constraint, sa.UniqueConstraint)
    }
    assert {entry["name"]: entry["column_names"] for entry in stored} == declared
