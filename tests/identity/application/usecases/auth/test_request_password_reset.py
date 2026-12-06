from datetime import timedelta
from unittest.mock import AsyncMock, Mock

import pytest

from lumen.core.email import EmailMessage, EmailRenderer, EmailSender
from lumen.core.errors import ExternalServiceError
from lumen.identity.application.dto.auth import RequestPasswordResetCommand
from lumen.identity.application.templates import TEMPLATES
from lumen.identity.application.usecases.auth import RequestPasswordResetUseCase

FRONTEND_URL = "https://lumenapp.lol/"


@pytest.fixture
def email_sender() -> AsyncMock:
    return AsyncMock(spec=EmailSender)


@pytest.fixture
def token_service(token_service) -> Mock:
    token_service.create_password_reset_token.return_value = "reset-token"
    return token_service


@pytest.fixture
def use_case(user_repo, token_service, email_sender) -> RequestPasswordResetUseCase:
    return RequestPasswordResetUseCase(
        user_repo,
        token_service,
        email_sender,
        EmailRenderer(TEMPLATES),
        FRONTEND_URL,
        timedelta(minutes=15),
    )


@pytest.fixture
def command() -> RequestPasswordResetCommand:
    return RequestPasswordResetCommand(email="tutor@lumen.io")


def sent(email_sender: AsyncMock) -> EmailMessage:
    email_sender.send.assert_awaited_once()
    message: EmailMessage = email_sender.send.await_args.args[0]
    return message


class TestRequestPasswordReset:
    async def test_looks_the_account_up_by_the_email_given(self, use_case, command, user_repo):
        await use_case(command)

        user_repo.get_by_email.assert_awaited_once_with("tutor@lumen.io")

    async def test_emails_a_reset_link_to_an_account_with_a_password(
        self, use_case, command, user_repo, user, email_sender
    ):
        user_repo.get_by_email.return_value = user

        await use_case(command)

        message = sent(email_sender)
        assert message.to == "tutor@lumen.io"
        assert "https://lumenapp.lol/reset-password/reset-token" in message.text
        assert "15 minutes" in message.text

    async def test_writes_the_reset_email(self, use_case, command, user_repo, user, email_sender):
        user_repo.get_by_email.return_value = user

        await use_case(command)

        message = sent(email_sender)
        assert message.subject == "Reset your Lumen password"
        for body in (message.text, message.html):
            assert "https://lumenapp.lol/reset-password/reset-token" in body
            assert "15 minutes" in body
            assert "password stays the same" in body
            assert "Replies to this address are not read" in body
            assert "tutor@lumen.io" not in body

    async def test_signs_the_link_with_the_current_token_version(
        self, use_case, command, user_repo, user, token_service
    ):
        user.token_version = 4
        user_repo.get_by_email.return_value = user

        await use_case(command)

        token_service.create_password_reset_token.assert_called_once_with(user.id, 4)

    async def test_emails_a_reset_link_to_a_google_only_account_too(
        self, use_case, command, user_repo, make_user, email_sender
    ):
        user_repo.get_by_email.return_value = make_user(password_hash=None)

        await use_case(command)

        message = sent(email_sender)
        assert "https://lumenapp.lol/reset-password/reset-token" in message.text

    async def test_sends_nothing_for_an_unknown_email(self, use_case, command, email_sender):
        await use_case(command)

        email_sender.send.assert_not_awaited()

    async def test_sends_nothing_to_a_deactivated_account(
        self, use_case, command, user_repo, user, email_sender
    ):
        user.deactivate()
        user_repo.get_by_email.return_value = user

        await use_case(command)

        email_sender.send.assert_not_awaited()

    async def test_swallows_a_failed_send(self, use_case, command, user_repo, user, email_sender):
        user_repo.get_by_email.return_value = user
        email_sender.send.side_effect = ExternalServiceError("MessageRejected")

        await use_case(command)

        email_sender.send.assert_awaited_once()

    async def test_writes_nothing(self, use_case, command, user_repo, user):
        user_repo.get_by_email.return_value = user

        await use_case(command)

        user_repo.update.assert_not_awaited()

    def test_rejects_an_invalid_email(self):
        with pytest.raises(ValueError, match="email"):
            RequestPasswordResetCommand(email="not-an-email")
