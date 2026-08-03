from datetime import timedelta
from uuid import uuid4

import pytest
import sqlalchemy as sa

from lumen.identity.domain.entities import OAuthConnection
from lumen.identity.domain.enums import OAuthProvider
from lumen.identity.infrastructure.db.repositories import SqlAlchemyOAuthConnectionRepository
from lumen.identity.infrastructure.security import FernetTokenEncryptor
from lumen.shared.domain.ids import UserId
from lumen.shared.domain.mixins import utcnow

KEY = "SNdLUf62447iFOPdMpivf3hxftozC0oCTYk7F-sboCI="


@pytest.fixture
def encryptor() -> FernetTokenEncryptor:
    return FernetTokenEncryptor(KEY)


@pytest.fixture
def connections(session, encryptor) -> SqlAlchemyOAuthConnectionRepository:
    return SqlAlchemyOAuthConnectionRepository(session, encryptor)


@pytest.fixture
async def stored_user(users, make_stored_user):
    user = make_stored_user()
    await users.save(user)
    return user


@pytest.fixture
def make_connection(stored_user):
    def build(**overrides) -> OAuthConnection:
        defaults = {
            "user_id": stored_user.id,
            "provider": OAuthProvider.GOOGLE,
            "provider_user_id": "google-sub-1",
            "provider_account_email": "tutor@gmail.com",
            "access_token": "access-token",
            "refresh_token": "refresh-token",
            "token_expires_at": utcnow() + timedelta(hours=1),
            "scope": "openid email profile",
        }
        return OAuthConnection(**(defaults | overrides))

    return build


class TestSave:
    async def test_round_trips_a_new_connection(self, connections, make_connection):
        connection = make_connection()

        await connections.save(connection)

        assert await connections.get_by_provider_user_id(OAuthProvider.GOOGLE, "google-sub-1")

    async def test_round_trips_every_field(self, connections, make_connection, stored_user):
        connection = make_connection(synced_calendar_id="primary")

        await connections.save(connection)
        loaded = await connections.get_by_provider_user_id(OAuthProvider.GOOGLE, "google-sub-1")

        assert loaded.id == connection.id
        assert loaded.user_id == stored_user.id
        assert loaded.provider is OAuthProvider.GOOGLE
        assert loaded.provider_account_email == "tutor@gmail.com"
        assert loaded.access_token == "access-token"
        assert loaded.refresh_token == "refresh-token"
        assert loaded.token_expires_at == connection.token_expires_at
        assert loaded.scope == "openid email profile"
        assert loaded.synced_calendar_id == "primary"

    async def test_keeps_a_connection_without_tokens(self, connections, make_connection):
        await connections.save(
            make_connection(access_token=None, refresh_token=None, token_expires_at=None)
        )

        loaded = await connections.get_by_provider_user_id(OAuthProvider.GOOGLE, "google-sub-1")
        assert loaded.access_token is None
        assert loaded.refresh_token is None

    async def test_updates_the_same_google_account_instead_of_inserting(
        self, connections, make_connection, session
    ):
        connection = make_connection()
        await connections.save(connection)

        connection.update_tokens("second-access", "second-refresh", None)
        await connections.save(connection)

        loaded = await connections.get_by_provider_user_id(OAuthProvider.GOOGLE, "google-sub-1")
        assert loaded.access_token == "second-access"
        assert await count_rows(session) == 1

    async def test_refuses_a_second_row_for_the_same_google_account(
        self, connections, make_connection, users, make_stored_user
    ):
        await connections.save(make_connection())
        other = make_stored_user("second@lumen.io")
        await users.save(other)

        await connections.save(make_connection(user_id=other.id))

        loaded = await connections.get_by_provider_user_id(OAuthProvider.GOOGLE, "google-sub-1")
        assert loaded.user_id != other.id


class TestEncryptionAtRest:
    async def test_never_stores_the_access_token_in_the_clear(
        self, connections, make_connection, session
    ):
        await connections.save(make_connection())

        stored = await stored_columns(session)
        assert stored.access_token_encrypted != "access-token"
        assert "access-token" not in stored.access_token_encrypted

    async def test_never_stores_the_refresh_token_in_the_clear(
        self, connections, make_connection, session
    ):
        await connections.save(make_connection())

        stored = await stored_columns(session)
        assert "refresh-token" not in stored.refresh_token_encrypted

    async def test_leaves_a_missing_token_null_rather_than_encrypting_nothing(
        self, connections, make_connection, session
    ):
        await connections.save(make_connection(refresh_token=None))

        assert (await stored_columns(session)).refresh_token_encrypted is None

    async def test_a_reader_with_another_key_cannot_decrypt(
        self, session, make_connection, connections
    ):
        await connections.save(make_connection())
        stranger = SqlAlchemyOAuthConnectionRepository(
            session, FernetTokenEncryptor("Zk8vXQ3n2mBcVfR7tYuIoP1aSdFgHjKlZxCvBnM0qWe=")
        )

        with pytest.raises(Exception, match="could not be decrypted"):
            await stranger.get_by_provider_user_id(OAuthProvider.GOOGLE, "google-sub-1")


class TestQueries:
    async def test_returns_nothing_for_an_unknown_google_account(self, connections):
        assert await connections.get_by_provider_user_id(OAuthProvider.GOOGLE, "nobody") is None

    async def test_finds_by_user_and_provider(self, connections, make_connection, stored_user):
        await connections.save(make_connection())

        found = await connections.get_by_user_id(stored_user.id, OAuthProvider.GOOGLE)

        assert found.provider_user_id == "google-sub-1"

    async def test_returns_nothing_for_a_user_without_a_connection(self, connections):
        assert await connections.get_by_user_id(UserId(uuid4()), OAuthProvider.GOOGLE) is None


class TestCascade:
    async def test_is_removed_together_with_its_user(
        self, connections, make_connection, users, stored_user, session
    ):
        await connections.save(make_connection())
        await session.commit()

        await users.delete(stored_user.id)

        assert (
            await connections.get_by_provider_user_id(OAuthProvider.GOOGLE, "google-sub-1") is None
        )


async def count_rows(session) -> int:
    return await session.scalar(sa.text("SELECT count(*) FROM oauth_connection"))


async def stored_columns(session):
    return (
        await session.execute(
            sa.text("SELECT access_token_encrypted, refresh_token_encrypted FROM oauth_connection")
        )
    ).one()
