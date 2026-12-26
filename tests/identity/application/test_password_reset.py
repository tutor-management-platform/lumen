import logging
from datetime import timedelta
from unittest.mock import AsyncMock, Mock

import pytest

from lumen.core.email import EmailMessage, EmailRenderer, EmailSender
from lumen.core.outbox import Outbox
from lumen.identity.application.password_reset import (
    TEMPLATES,
    RequestPasswordResetCommand,
    RequestPasswordResetUseCase,
    ResetPasswordCommand,
    ResetPasswordUseCase,
    SendPasswordResetEmail,
    SendPasswordResetEmailUseCase,
)
from lumen.identity.application.ports import PasswordResetClaims
from lumen.identity.domain.exceptions import InvalidResetTokenError, TokenExpiredError
from lumen.shared.errors import AuthenticationError, ExternalServiceError

FRONTEND_URL = "https://lumenapp.lol/"


@pytest.fixture
def user_repo(user_repo):
    user_repo.exists_by_email.return_value = False
    user_repo.get_by_email.return_value = None
    return user_repo


class TestRequestPasswordReset:
    @pytest.fixture
    def outbox(self) -> AsyncMock:
        return AsyncMock(spec=Outbox)

    @pytest.fixture
    def use_case(self, uow, user_repo, outbox) -> RequestPasswordResetUseCase:
        return RequestPasswordResetUseCase(uow, user_repo, outbox)

    @pytest.fixture
    def command(self) -> RequestPasswordResetCommand:
        return RequestPasswordResetCommand(email="tutor@lumen.io")

    # GIVEN an active account
    # WHEN a password reset is requested for its address
    # THEN the email is put in the outbox before the commit
    async def test_queues_the_email_for_an_active_account_before_committing(
        self, use_case, command, user_repo, user, outbox, uow
    ):
        user_repo.get_by_email.return_value = user
        order = Mock()
        order.attach_mock(outbox.enqueue, "enqueue")
        order.attach_mock(uow.commit, "commit")

        await use_case(command)

        outbox.enqueue.assert_awaited_once_with(user.id, SendPasswordResetEmail())
        assert [name for name, *_ in order.mock_calls] == ["enqueue", "commit"]

    # GIVEN an address without an account
    # WHEN a password reset is requested for it
    # THEN nothing is queued, and no error is raised
    async def test_queues_nothing_for_an_unknown_email(self, use_case, command, outbox, uow):
        await use_case(command)

        outbox.enqueue.assert_not_awaited()
        uow.commit.assert_not_awaited()

    # GIVEN a deactivated account
    # WHEN a password reset is requested for its address
    # THEN nothing is queued
    async def test_queues_nothing_for_a_deactivated_account(
        self, use_case, command, user_repo, user, outbox
    ):
        user.deactivate()
        user_repo.get_by_email.return_value = user

        await use_case(command)

        outbox.enqueue.assert_not_awaited()


def sent(email_sender: AsyncMock) -> EmailMessage:
    email_sender.send.assert_awaited_once()
    message: EmailMessage = email_sender.send.await_args.args[0]
    return message


class TestSendPasswordResetEmail:
    @pytest.fixture
    def email_sender(self) -> AsyncMock:
        return AsyncMock(spec=EmailSender)

    @pytest.fixture
    def token_service(self, token_service) -> Mock:
        token_service.create_password_reset_token.return_value = "reset-token"
        return token_service

    @pytest.fixture
    def stored(self, user_repo, user):
        user_repo.get_by_id.return_value = user
        return user

    @pytest.fixture
    def use_case(self, user_repo, token_service, email_sender) -> SendPasswordResetEmailUseCase:
        return SendPasswordResetEmailUseCase(
            user_repo,
            token_service,
            email_sender,
            EmailRenderer(TEMPLATES),
            FRONTEND_URL,
            timedelta(minutes=15),
        )

    # GIVEN an active account
    # WHEN the reset email is sent
    # THEN it has the link and its lifetime, and the address is not in the body
    async def test_emails_a_reset_link_with_its_lifetime(self, use_case, stored, email_sender):
        await use_case(stored.id)

        message = sent(email_sender)
        assert (message.to, message.subject) == ("tutor@lumen.io", "Reset your Lumen password")
        for body in (message.text, message.html):
            assert "https://lumenapp.lol/reset-password/reset-token" in body
            assert "15 minutes" in body
            assert "tutor@lumen.io" not in body

    # GIVEN an account whose tokens carry version 4
    # WHEN the reset email is sent
    # THEN the link is signed with version 4
    async def test_signs_the_link_with_the_token_version_at_send_time(
        self, use_case, stored, token_service
    ):
        stored.token_version = 4

        await use_case(stored.id)

        token_service.create_password_reset_token.assert_called_once_with(stored.id, 4)

    # GIVEN an account that was deleted or deactivated after the request
    # WHEN the reset email is due
    # THEN nothing is sent
    @pytest.mark.parametrize("state", ["deleted", "deactivated"])
    async def test_sends_nothing_to_an_account_that_changed_since_the_request(
        self, use_case, stored, user_repo, email_sender, state
    ):
        if state == "deleted":
            user_repo.get_by_id.return_value = None
        else:
            stored.deactivate()

        await use_case(stored.id)

        email_sender.send.assert_not_awaited()

    # GIVEN an email service that fails
    # WHEN the reset email is sent
    # THEN the error is passed on, so that the outbox tries again
    async def test_a_failed_send_is_left_to_the_retry(self, use_case, stored, email_sender):
        email_sender.send.side_effect = ExternalServiceError("Throttling")

        with pytest.raises(ExternalServiceError):
            await use_case(stored.id)


class TestResetPassword:
    @pytest.fixture
    def token_service(self, token_service, user) -> Mock:
        token_service.decode_password_reset_token.return_value = PasswordResetClaims(
            user_id=user.id, token_version=0
        )
        return token_service

    @pytest.fixture
    def user_repo(self, user_repo, user) -> AsyncMock:
        user_repo.get_for_update.return_value = user
        return user_repo

    @pytest.fixture
    def use_case(self, uow, user_repo, password_hasher, token_service) -> ResetPasswordUseCase:
        return ResetPasswordUseCase(uow, user_repo, password_hasher, token_service)

    @pytest.fixture
    def command(self) -> ResetPasswordCommand:
        return ResetPasswordCommand(token="reset-token", new_password="n3w-password")

    # GIVEN a valid reset link and a new password
    # WHEN the link is used
    # THEN the hash of the new password is stored, and the token version goes up
    async def test_replaces_the_password_revokes_old_sessions_and_commits(
        self, use_case, command, user_repo, password_hasher, user, uow
    ):
        password_hasher.hash.return_value = "new-hash"

        await use_case(command)

        password_hasher.hash.assert_awaited_once_with("n3w-password")
        user_repo.update.assert_awaited_once_with(user)
        assert (user.password_hash, user.token_version) == ("new-hash", 1)
        uow.commit.assert_awaited_once()

    # GIVEN a valid reset link of a user
    # WHEN the link is used
    # THEN this user is read with a lock
    async def test_locks_the_user_named_by_the_token(
        self, use_case, command, token_service, user_repo, user
    ):
        await use_case(command)

        token_service.decode_password_reset_token.assert_called_once_with("reset-token")
        user_repo.get_for_update.assert_awaited_once_with(user.id)

    # GIVEN a valid reset link
    # WHEN the link is used
    # THEN the log has the id of the user, but not the token
    async def test_logs_the_reset_without_the_token(self, use_case, command, user, caplog):
        with caplog.at_level(logging.INFO):
            await use_case(command)

        assert str(user.id) in caplog.text
        assert "reset-token" not in caplog.text

    # GIVEN a token that is invalid or has expired
    # WHEN the link is used
    # THEN it is refused as invalid or expired, and no user is read
    @pytest.mark.parametrize(
        "error",
        [AuthenticationError("Invalid token"), TokenExpiredError("Token has expired")],
        ids=["invalid", "expired"],
    )
    async def test_rejects_a_token_the_service_refuses(
        self, use_case, command, token_service, user_repo, error
    ):
        token_service.decode_password_reset_token.side_effect = error

        with pytest.raises(InvalidResetTokenError, match="invalid or has expired"):
            await use_case(command)

        user_repo.get_for_update.assert_not_awaited()

    # GIVEN a reset link and an account that got a new password, was deleted or deactivated
    # WHEN the link is used
    # THEN it is refused as invalid or expired
    @pytest.mark.parametrize("state", ["password-replaced", "deleted", "deactivated"])
    async def test_rejects_a_link_of_an_account_that_changed(
        self, use_case, command, user, user_repo, state
    ):
        if state == "password-replaced":
            user.change_password("earlier-hash")
        elif state == "deleted":
            user_repo.get_for_update.return_value = None
        else:
            user.deactivate()

        with pytest.raises(InvalidResetTokenError, match="invalid or has expired"):
            await use_case(command)

    # GIVEN a reset link issued before the password was replaced
    # WHEN the link is used
    # THEN nothing is hashed, stored or committed
    async def test_changes_nothing_when_the_link_is_rejected(
        self, use_case, command, user, user_repo, password_hasher, uow
    ):
        user.change_password("earlier-hash")

        with pytest.raises(InvalidResetTokenError):
            await use_case(command)

        password_hasher.hash.assert_not_awaited()
        user_repo.update.assert_not_awaited()
        uow.commit.assert_not_awaited()

    # GIVEN a new password that is too short or too long
    # WHEN a command to reset the password is built
    # THEN the password is refused
    @pytest.mark.parametrize("password", ["short", "x" * 129], ids=["too-short", "too-long"])
    def test_rejects_a_password_outside_the_allowed_length(self, password):
        with pytest.raises(ValueError, match="new_password"):
            ResetPasswordCommand(token="reset-token", new_password=password)
