import re

import pytest

from lumen.core.errors import ResourceAlreadyExistsError
from lumen.identity.application.dto.auth import RegisterUserCommand
from lumen.identity.application.usecases.auth import RegisterUserUseCase
from lumen.identity.domain.entities import TutorProfile
from lumen.identity.domain.enums import Role


@pytest.fixture
def use_case(uow, user_repo, tutor_profile_repo, password_hasher) -> RegisterUserUseCase:
    return RegisterUserUseCase(uow, user_repo, tutor_profile_repo, password_hasher)


@pytest.fixture
def command() -> RegisterUserCommand:
    return RegisterUserCommand(
        email="tutor@lumen.io",
        password="s3cret-password",
        full_name="Ada Lovelace",
        role=Role.TUTOR,
    )


class TestRegisterUser:
    async def test_stores_the_user(self, use_case, command, user_repo):
        await use_case.execute(command)

        saved = user_repo.create.await_args.args[0]
        assert saved.email == "tutor@lumen.io"
        assert saved.full_name == "Ada Lovelace"
        assert saved.role is Role.TUTOR

    async def test_never_stores_the_raw_password(self, use_case, command, user_repo):
        await use_case.execute(command)

        assert user_repo.create.await_args.args[0].password_hash == "hashed"

    async def test_hashes_the_password_given(self, use_case, command, password_hasher):
        await use_case.execute(command)

        password_hasher.hash.assert_called_once_with("s3cret-password")

    async def test_creates_a_profile_for_a_tutor(
        self, use_case, command, user_repo, tutor_profile_repo
    ):
        await use_case.execute(command)

        profile = tutor_profile_repo.create.await_args.args[0]
        assert isinstance(profile, TutorProfile)
        assert profile.user_id == user_repo.create.await_args.args[0].id

    async def test_creates_no_profile_for_a_student(self, use_case, command, tutor_profile_repo):
        await use_case.execute(command.model_copy(update={"role": Role.STUDENT}))

        tutor_profile_repo.create.assert_not_awaited()

    async def test_rejects_an_email_already_registered(
        self, use_case, command, user_repo, tutor_profile_repo
    ):
        user_repo.exists_by_email.return_value = True

        with pytest.raises(ResourceAlreadyExistsError, match=re.escape("tutor@lumen.io")):
            await use_case.execute(command)

        user_repo.create.assert_not_awaited()
        tutor_profile_repo.create.assert_not_awaited()

    @pytest.mark.parametrize("password", ["short", "", "x" * 129])
    def test_rejects_a_password_outside_the_allowed_length(self, password):
        with pytest.raises(ValueError, match="password"):
            RegisterUserCommand(
                email="tutor@lumen.io",
                password=password,
                full_name="Ada",
                role=Role.TUTOR,
            )
