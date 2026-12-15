from unittest.mock import AsyncMock, Mock

import pytest

from lumen.core.outbox import Outbox
from lumen.identity.application.dto.auth import RequestPasswordResetCommand, SendPasswordResetEmail
from lumen.identity.application.usecases.auth import RequestPasswordResetUseCase


@pytest.fixture
def outbox() -> AsyncMock:
    return AsyncMock(spec=Outbox)


@pytest.fixture
def use_case(uow, user_repo, outbox) -> RequestPasswordResetUseCase:
    return RequestPasswordResetUseCase(uow, user_repo, outbox)


@pytest.fixture
def command() -> RequestPasswordResetCommand:
    return RequestPasswordResetCommand(email="tutor@lumen.io")


class TestRequestPasswordReset:
    async def test_looks_the_account_up_by_the_email_given(self, use_case, command, user_repo):
        await use_case(command)

        user_repo.get_by_email.assert_awaited_once_with("tutor@lumen.io")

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

    async def test_queues_nothing_for_an_unknown_email(self, use_case, command, outbox, uow):
        await use_case(command)

        outbox.enqueue.assert_not_awaited()
        uow.commit.assert_not_awaited()

    async def test_queues_nothing_for_a_deactivated_account(
        self, use_case, command, user_repo, user, outbox
    ):
        user.deactivate()
        user_repo.get_by_email.return_value = user

        await use_case(command)

        outbox.enqueue.assert_not_awaited()

    def test_rejects_an_invalid_email(self):
        with pytest.raises(ValueError, match="email"):
            RequestPasswordResetCommand(email="not-an-email")
