from datetime import timedelta
from unittest.mock import AsyncMock, Mock

import pytest

from lumen.core.email import EmailMessage, EmailRenderer, EmailSender
from lumen.core.errors import ExternalServiceError
from lumen.identity.application.templates import TEMPLATES
from lumen.identity.application.usecases.auth import SendPasswordResetEmailUseCase

FRONTEND_URL = "https://lumenapp.lol/"


@pytest.fixture
def email_sender() -> AsyncMock:
    return AsyncMock(spec=EmailSender)


@pytest.fixture
def token_service(token_service) -> Mock:
    token_service.create_password_reset_token.return_value = "reset-token"
    return token_service


@pytest.fixture
def stored(user_repo, user):
    user_repo.get_by_id.return_value = user
    return user


@pytest.fixture
def use_case(user_repo, token_service, email_sender) -> SendPasswordResetEmailUseCase:
    return SendPasswordResetEmailUseCase(
        user_repo,
        token_service,
        email_sender,
        EmailRenderer(TEMPLATES),
        FRONTEND_URL,
        timedelta(minutes=15),
    )


def sent(email_sender: AsyncMock) -> EmailMessage:
    email_sender.send.assert_awaited_once()
    message: EmailMessage = email_sender.send.await_args.args[0]
    return message


class TestSendPasswordResetEmail:
    async def test_emails_a_reset_link_to_the_account(self, use_case, stored, email_sender):
        await use_case(stored.id)

        message = sent(email_sender)
        assert message.to == "tutor@lumen.io"
        assert "https://lumenapp.lol/reset-password/reset-token" in message.text
        assert "15 minutes" in message.text

    async def test_writes_the_reset_email(self, use_case, stored, email_sender):
        await use_case(stored.id)

        message = sent(email_sender)
        assert message.subject == "Reset your Lumen password"
        for body in (message.text, message.html):
            assert "https://lumenapp.lol/reset-password/reset-token" in body
            assert "15 minutes" in body
            assert "password stays the same" in body
            assert "Replies to this address are not read" in body
            assert "tutor@lumen.io" not in body

    async def test_signs_the_link_with_the_token_version_at_send_time(
        self, use_case, stored, token_service
    ):
        stored.token_version = 4

        await use_case(stored.id)

        token_service.create_password_reset_token.assert_called_once_with(stored.id, 4)

    async def test_emails_a_google_only_account_too(
        self, use_case, user_repo, make_user, email_sender
    ):
        account = make_user(password_hash=None)
        user_repo.get_by_id.return_value = account

        await use_case(account.id)

        assert "reset-password/reset-token" in sent(email_sender).text

    async def test_sends_nothing_to_an_account_deleted_since_the_request(
        self, use_case, stored, user_repo, email_sender
    ):
        user_repo.get_by_id.return_value = None

        await use_case(stored.id)

        email_sender.send.assert_not_awaited()

    async def test_sends_nothing_to_an_account_deactivated_since_the_request(
        self, use_case, stored, email_sender
    ):
        stored.deactivate()

        await use_case(stored.id)

        email_sender.send.assert_not_awaited()

    async def test_a_failed_send_is_left_to_the_retry(self, use_case, stored, email_sender):
        email_sender.send.side_effect = ExternalServiceError("Throttling")

        with pytest.raises(ExternalServiceError):
            await use_case(stored.id)
