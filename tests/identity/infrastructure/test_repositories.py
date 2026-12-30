from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.identity.domain.oauth import OAuthConnection, OAuthProvider
from lumen.identity.domain.user import TutorProfile
from lumen.identity.infrastructure.models import (
    OAuthConnectionModel,
    TutorProfileModel,
    UserModel,
)
from lumen.identity.infrastructure.repositories import (
    SqlAlchemyOAuthConnectionRepository,
    SqlAlchemyTutorProfileRepository,
    SqlAlchemyUserRepository,
)
from lumen.identity.infrastructure.security import FernetTokenEncryptor
from lumen.shared.domain.ids import UserId
from lumen.shared.domain.mixins import utcnow
from lumen.shared.domain.value_objects import Money

KEY = "SNdLUf62447iFOPdMpivf3hxftozC0oCTYk7F-sboCI="


class TestUserRepository:
    class TestSave:
        # GIVEN a user with every field filled or with the optional ones empty
        # WHEN the user is stored and read back
        # THEN the stored user has the same values
        @pytest.mark.parametrize(
            "filled", [True, False], ids=["every-field", "optional-fields-empty"]
        )
        async def test_round_trips_a_new_user(self, users, make_stored_user, filled):
            user = make_stored_user()
            if filled:
                user.update_profile(
                    full_name="Ada King",
                    phone="+48221234567",
                    bio="Mathematician",
                    timezone=ZoneInfo("America/New_York"),
                    locale="pl",
                )
                user.change_avatar(f"avatars/{user.id}/019273a4-0000-7000-8000-000000000001.png")
                user.record_login()
                user.change_password("second-hash")
            else:
                user.password_hash = None

            await users.create(user)

            assert (await users.get_by_id(user.id)).model_dump() == user.model_dump()

        # GIVEN a stored user
        # WHEN the profile and the password change and the user is saved again
        # THEN the same row holds every new value
        async def test_updates_an_existing_user_instead_of_inserting(self, users, make_stored_user):
            user = make_stored_user()
            await users.create(user)

            user.update_profile("Ada King", None, None, user.timezone, user.locale)
            user.change_password("second-hash")
            await users.update(user)

            assert (await users.get_by_id(user.id)).model_dump() == user.model_dump()
            assert len(await users.get_by_ids([user.id])) == 1

        # GIVEN a user whose password and profile changed after a login had read the row
        # WHEN that login is recorded
        # THEN only the time of the login and of the update are new
        async def test_records_a_login_without_touching_the_rest_of_the_row(
            self, users, make_stored_user
        ):
            stale = make_stored_user()
            await users.create(stale)
            current = stale.model_copy()
            current.change_password("second-hash")
            current.update_profile("Ada King", None, "Bio", current.timezone, current.locale)
            await users.update(current)

            stale.record_login()
            await users.record_login(stale)

            assert (await users.get_by_id(stale.id)).model_dump() == current.model_dump() | {
                "last_login_at": stale.last_login_at,
                "updated_at": stale.updated_at,
            }

        # GIVEN a stored user
        # WHEN another user is stored with the same address in a different letter case
        # THEN the database refuses it
        async def test_refuses_an_email_that_differs_only_by_case(self, users, make_stored_user):
            user = make_stored_user()
            await users.create(user)

            with pytest.raises(IntegrityError):
                await users.create(
                    user.model_copy(update={"id": UserId(uuid4()), "email": "Tutor@Lumen.io"})
                )

    class TestQueries:
        # GIVEN a stored user
        # WHEN a user is read by this id and by an unknown one, with a lock and without it
        # THEN the stored user is found, and nothing is returned for the unknown id
        async def test_finds_a_user_for_update_and_nothing_for_an_unknown_id(
            self, users, make_stored_user
        ):
            user = make_stored_user()
            await users.create(user)

            assert await users.get_for_update(user.id) == user
            assert await users.get_for_update(UserId(uuid4())) is None
            assert await users.get_by_id(UserId(uuid4())) is None

        # GIVEN a session that has loaded a user whom another session changed since
        # WHEN the first session reads the user for an update
        # THEN it gets the committed change, not the row it had loaded
        async def test_reads_the_row_again_when_it_locks_it(self, session, users, make_stored_user):
            user = make_stored_user()
            await users.create(user)
            await session.commit()
            loaded = await session.get(UserModel, user.id)
            async with AsyncSession(session.bind) as other:
                user.change_password("second-hash")
                await SqlAlchemyUserRepository(other).update(user)
                await other.commit()

            locked = await users.get_for_update(user.id)

            assert loaded is not None
            assert (locked.password_hash, locked.token_version) == ("second-hash", 1)

        # GIVEN a user locked for an update
        # WHEN another session stores a row that refers to that user
        # THEN it does not wait for the lock
        async def test_a_locked_user_can_still_be_referenced_by_a_new_row(
            self, session, users, make_stored_user
        ):
            user = make_stored_user()
            await users.create(user)
            await session.commit()
            await users.get_for_update(user.id)

            async with AsyncSession(session.bind) as other:
                await other.execute(sa.text("SET LOCAL lock_timeout = '500ms'"))
                await SqlAlchemyTutorProfileRepository(other).create(TutorProfile(user_id=user.id))
                await other.commit()

        # GIVEN a stored user
        # WHEN a user is looked up by the address in mixed case and by an unknown address
        # THEN the first lookup finds the user, and the second finds nothing
        async def test_finds_by_email_in_any_case(self, users, make_stored_user):
            user = make_stored_user()
            await users.create(user)

            assert await users.get_by_email("Tutor@LUMEN.io") == user
            assert await users.get_by_email("nobody@lumen.io") is None

        # GIVEN a stored user
        # WHEN an address is checked in mixed case, and then an unknown one
        # THEN the first is taken, and the second is free
        async def test_reports_an_existing_email_in_any_case(self, users, make_stored_user):
            await users.create(make_stored_user())

            assert await users.exists_by_email("TUTOR@lumen.io")
            assert not await users.exists_by_email("other@lumen.io")

        # GIVEN two stored users
        # WHEN users are read by both ids and an unknown one, and by an empty list
        # THEN both are returned, and the empty list returns nothing
        async def test_finds_several_users_by_id(self, users, make_stored_user):
            first = make_stored_user("first@lumen.io")
            second = make_stored_user("second@lumen.io")
            await users.create(first)
            await users.create(second)

            found = await users.get_by_ids([first.id, second.id, UserId(uuid4())])

            assert {user.id for user in found} == {first.id, second.id}
            assert await users.get_by_ids([]) == []

    class TestDelete:
        # GIVEN a stored user
        # WHEN the user is deleted
        # THEN the user can no longer be read
        async def test_deletes_by_id(self, users, make_stored_user):
            user = make_stored_user()
            await users.create(user)

            await users.delete(user.id)

            assert await users.get_by_id(user.id) is None

        # GIVEN users deactivated 40 days ago and today, and an active user
        # WHEN users deactivated more than 30 days ago are deleted
        # THEN only the first one is removed, and the key of their avatar is returned
        async def test_deletes_only_users_deactivated_before_the_cutoff(
            self, users, make_stored_user
        ):
            old = make_stored_user("old@lumen.io")
            recent = make_stored_user("recent@lumen.io")
            active = make_stored_user("active@lumen.io")
            old.deactivate()
            old.deactivated_at = datetime.now(UTC) - timedelta(days=40)
            old.change_avatar("avatars/old/a.png")
            recent.deactivate()
            for user in (old, recent, active):
                await users.create(user)

            deleted = await users.delete_deactivated_before(datetime.now(UTC) - timedelta(days=30))

            assert deleted == ["avatars/old/a.png"]
            assert await users.get_by_id(old.id) is None
            assert await users.get_by_id(recent.id) is not None
            assert await users.get_by_id(active.id) is not None


class TestTutorProfileRepository:
    # GIVEN a tutor profile with a price, with a price of zero or without one
    # WHEN it is stored and read back
    # THEN the price and its currency are the same
    @pytest.mark.parametrize(
        "price",
        [
            None,
            Money(amount=Decimal("150.00"), currency="EUR"),
            Money(amount=Decimal(0), currency="EUR"),
        ],
        ids=["no-price", "priced", "free"],
    )
    async def test_round_trips_the_price_and_its_currency(
        self, users, profiles, make_stored_user, price
    ):
        user = make_stored_user()
        await users.create(user)
        profile = TutorProfile(user_id=user.id)
        profile.update_pricing(price)

        await profiles.create(profile)

        assert (await profiles.get_by_user_id(user.id)).default_lesson_price == price

    # GIVEN a stored tutor profile
    # WHEN its price is changed and updated
    # THEN the new price is read back
    async def test_updates_an_existing_profile(self, users, profiles, make_stored_user):
        user = make_stored_user()
        await users.create(user)
        profile = TutorProfile(user_id=user.id)
        await profiles.create(profile)

        profile.update_pricing(Money(amount=Decimal("200.00"), currency="PLN"))
        await profiles.update(profile)

        assert (await profiles.get_by_user_id(user.id)).default_lesson_price == Money(
            amount=Decimal("200.00"), currency="PLN"
        )

    # GIVEN a negative default price
    # WHEN a tutor profile is stored with it
    # THEN the database refuses it
    async def test_refuses_a_negative_price(self, users, session, make_stored_user):
        user = make_stored_user()
        await users.create(user)
        session.add(TutorProfileModel(user_id=user.id, default_lesson_price=Decimal("-0.01")))

        with pytest.raises(IntegrityError, match="chk_tutor_profile_default_lesson_price"):
            await session.flush()

    # GIVEN an id that belongs to no user
    # WHEN the tutor profile is read by it
    # THEN nothing is returned
    async def test_returns_nothing_for_an_unknown_user(self, profiles):
        assert await profiles.get_by_user_id(UserId(uuid4())) is None

    # GIVEN a stored tutor profile
    # WHEN its user is deleted
    # THEN the profile is removed too
    async def test_is_removed_together_with_its_user(
        self, users, profiles, session, make_stored_user
    ):
        user = make_stored_user()
        await users.create(user)
        await profiles.create(TutorProfile(user_id=user.id))
        await session.commit()

        await users.delete(user.id)

        assert await profiles.get_by_user_id(user.id) is None


async def count_rows(session) -> int:
    return await session.scalar(sa.text("SELECT count(*) FROM oauth_connection"))


async def stored_columns(session):
    return (
        await session.execute(
            sa.text("SELECT access_token_encrypted, refresh_token_encrypted FROM oauth_connection")
        )
    ).one()


class TestOAuthConnectionRepository:
    @pytest.fixture
    def encryptor(self) -> FernetTokenEncryptor:
        return FernetTokenEncryptor(KEY)

    @pytest.fixture
    def connections(self, session, encryptor) -> SqlAlchemyOAuthConnectionRepository:
        return SqlAlchemyOAuthConnectionRepository(session, encryptor)

    @pytest.fixture
    async def stored_user(self, users, make_stored_user):
        user = make_stored_user()
        await users.create(user)
        return user

    @pytest.fixture
    def make_connection(self, stored_user):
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
        # GIVEN a connection with tokens or without them
        # WHEN it is stored and read back
        # THEN the stored connection has the same values
        @pytest.mark.parametrize(
            "with_tokens", [True, False], ids=["with-tokens", "without-tokens"]
        )
        async def test_round_trips_every_field(self, connections, make_connection, with_tokens):
            connection = (
                make_connection()
                if with_tokens
                else make_connection(access_token=None, refresh_token=None, token_expires_at=None)
            )

            await connections.create(connection)
            loaded = await connections.get_by_provider_user_id(OAuthProvider.GOOGLE, "google-sub-1")

            assert loaded.model_dump(exclude={"created_at", "updated_at"}) == connection.model_dump(
                exclude={"created_at", "updated_at"}
            )

        # GIVEN a stored connection
        # WHEN its tokens are renewed and updated
        # THEN the new token is read back, and there is still one row
        async def test_updates_the_same_google_account_instead_of_inserting(
            self, connections, make_connection, session
        ):
            connection = make_connection()
            await connections.create(connection)

            connection.renew_tokens("second-access", "second-refresh", None)
            await connections.update(connection)

            loaded = await connections.get_by_provider_user_id(OAuthProvider.GOOGLE, "google-sub-1")
            assert loaded.access_token == "second-access"
            assert await count_rows(session) == 1

        # GIVEN a Google account connected by one user
        # WHEN the same account is stored for another user
        # THEN the database refuses it
        async def test_refuses_a_second_row_for_the_same_google_account(
            self, connections, make_connection, users, make_stored_user
        ):
            await connections.create(make_connection())
            other = make_stored_user("second@lumen.io")
            await users.create(other)

            with pytest.raises(IntegrityError):
                await connections.create(make_connection(user_id=other.id))

        # GIVEN a user with a Google account connected
        # WHEN another Google account is stored for the same user
        # THEN the database refuses the row
        async def test_refuses_a_second_google_account_of_the_same_user(
            self, connections, make_connection
        ):
            await connections.create(make_connection())

            with pytest.raises(IntegrityError, match="uq_oauth_connection_user_id_provider"):
                await connections.create(make_connection(provider_user_id="google-sub-2"))

        # GIVEN a user with a Google account connected
        # WHEN a Zoom account is stored for the same user
        # THEN each provider returns its own account
        async def test_stores_zoom_next_to_google(self, connections, make_connection, stored_user):
            await connections.create(make_connection())

            await connections.create(
                make_connection(provider=OAuthProvider.ZOOM, provider_user_id="zoom-user-1")
            )

            google = await connections.get_by_user_id(stored_user.id, OAuthProvider.GOOGLE)
            zoom = await connections.get_by_user_id(stored_user.id, OAuthProvider.ZOOM)
            assert (google.provider_user_id, zoom.provider_user_id) == (
                "google-sub-1",
                "zoom-user-1",
            )

        # GIVEN a user with a Google account connected
        # WHEN another user connects a different Google account
        # THEN each user has their own account
        async def test_stores_a_google_account_for_each_user(
            self, connections, make_connection, users, make_stored_user, stored_user
        ):
            await connections.create(make_connection())
            other = make_stored_user("second@lumen.io")
            await users.create(other)

            await connections.create(
                make_connection(user_id=other.id, provider_user_id="google-sub-2")
            )

            first = await connections.get_by_user_id(stored_user.id, OAuthProvider.GOOGLE)
            second = await connections.get_by_user_id(other.id, OAuthProvider.GOOGLE)
            assert (first.provider_user_id, second.provider_user_id) == (
                "google-sub-1",
                "google-sub-2",
            )

    class TestEncryptionAtRest:
        # GIVEN a connection with tokens
        # WHEN it is stored
        # THEN neither token can be read in the table
        async def test_never_stores_a_token_in_the_clear(
            self, connections, make_connection, session
        ):
            await connections.create(make_connection())

            stored = await stored_columns(session)
            assert "access-token" not in stored.access_token_encrypted
            assert "refresh-token" not in stored.refresh_token_encrypted

        # GIVEN a connection without a refresh token
        # WHEN it is stored
        # THEN the column of the refresh token is null
        async def test_leaves_a_missing_token_null_rather_than_encrypting_nothing(
            self, connections, make_connection, session
        ):
            await connections.create(make_connection(refresh_token=None))

            assert (await stored_columns(session)).refresh_token_encrypted is None

        # GIVEN a connection stored with one encryption key
        # WHEN it is read with another key
        # THEN an error says that the token could not be decrypted
        async def test_a_reader_with_another_key_cannot_decrypt(
            self, session, make_connection, connections
        ):
            await connections.create(make_connection())
            stranger = SqlAlchemyOAuthConnectionRepository(
                session, FernetTokenEncryptor("Zk8vXQ3n2mBcVfR7tYuIoP1aSdFgHjKlZxCvBnM0qWe=")
            )

            with pytest.raises(Exception, match="could not be decrypted"):
                await stranger.get_by_provider_user_id(OAuthProvider.GOOGLE, "google-sub-1")

    class TestQueries:
        # GIVEN an empty table of connections
        # WHEN a connection is looked up by an unknown Google account
        # THEN nothing is returned
        async def test_returns_nothing_for_an_unknown_google_account(self, connections):
            assert await connections.get_by_provider_user_id(OAuthProvider.GOOGLE, "nobody") is None

        # GIVEN a stored Google connection of a user
        # WHEN the connection is looked up for this user and for an unknown one
        # THEN only the first lookup finds it
        async def test_finds_by_user_and_provider(self, connections, make_connection, stored_user):
            await connections.create(make_connection())

            found = await connections.get_by_user_id(stored_user.id, OAuthProvider.GOOGLE)

            assert found.provider_user_id == "google-sub-1"
            assert await connections.get_by_user_id(UserId(uuid4()), OAuthProvider.GOOGLE) is None

    class TestLock:
        @pytest.fixture
        async def stored(self, session, connections, make_connection) -> OAuthConnection:
            connection = make_connection()
            await connections.create(connection)
            await session.commit()
            return connection

        # GIVEN a stored Google account
        # WHEN it is found by its id at Google, for an update or not
        # THEN another session is kept from the row only in the first case
        @pytest.mark.parametrize("for_update", [False, True], ids=["plain-read", "for-update"])
        async def test_finding_by_google_account_locks_the_row_only_for_an_update(
            self, session, connections, stored, for_update
        ):
            await connections.get_by_provider_user_id(
                OAuthProvider.GOOGLE, "google-sub-1", for_update=for_update
            )

            async with AsyncSession(session.bind) as other:
                lock = other.execute(
                    sa.select(OAuthConnectionModel.id).with_for_update(nowait=True)
                )
                if for_update:
                    with pytest.raises(DBAPIError, match="could not obtain lock"):
                        await lock
                else:
                    assert (await lock).scalar_one() == stored.id

        # GIVEN a session that has loaded a Google account whose tokens changed since
        # WHEN the first session finds the account for an update
        # THEN it gets the committed tokens, not the ones it had loaded
        async def test_reads_the_row_again_when_it_locks_it(
            self, session, connections, stored, encryptor
        ):
            loaded = await session.get(OAuthConnectionModel, stored.id)
            async with AsyncSession(session.bind) as other:
                stored.renew_tokens("second-access", None, None)
                await SqlAlchemyOAuthConnectionRepository(other, encryptor).update(stored)
                await other.commit()

            locked = await connections.get_by_provider_user_id(
                OAuthProvider.GOOGLE, "google-sub-1", for_update=True
            )

            assert loaded is not None
            assert locked.access_token == "second-access"

    class TestCascade:
        # GIVEN a user with a stored connection
        # WHEN the user is deleted
        # THEN the connection is removed too
        async def test_is_removed_together_with_its_user(
            self, connections, make_connection, users, stored_user, session
        ):
            await connections.create(make_connection())
            await session.commit()

            await users.delete(stored_user.id)

            assert (
                await connections.get_by_provider_user_id(OAuthProvider.GOOGLE, "google-sub-1")
                is None
            )
