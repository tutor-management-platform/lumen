from uuid import uuid4
from zoneinfo import ZoneInfo

from pydantic import AwareDatetime, ConfigDict, Field

from lumen.core.errors import InvalidStateError
from lumen.identity.domain.enums import Role
from lumen.shared.domain.ids import UserId
from lumen.shared.domain.mixins import TimestampMixin, utcnow
from lumen.shared.domain.value_objects import Email, LocaleCode, PhoneNumber


class User(TimestampMixin):
    model_config = ConfigDict(from_attributes=True)

    id: UserId = Field(default_factory=lambda: UserId(uuid4()))
    email: Email
    password_hash: str | None
    full_name: str = Field(min_length=1, max_length=150)
    role: Role
    timezone: ZoneInfo = ZoneInfo("Europe/Warsaw")
    locale: LocaleCode = "en"
    phone: PhoneNumber | None = None
    avatar_url: str | None = None
    bio: str | None = None
    deactivated_at: AwareDatetime | None = None
    last_login_at: AwareDatetime | None = None

    @property
    def is_active(self) -> bool:
        return self.deactivated_at is None

    @property
    def has_password(self) -> bool:
        return self.password_hash is not None

    def update_profile(
        self,
        full_name: str,
        phone: PhoneNumber | None,
        avatar_url: str | None,
        bio: str | None,
        timezone: ZoneInfo,
        locale: LocaleCode,
    ) -> None:
        self.full_name = full_name
        self.phone = phone
        self.avatar_url = avatar_url
        self.bio = bio
        self.timezone = timezone
        self.locale = locale
        self.updated_at = utcnow()

    def change_password(self, password_hash: str) -> None:
        self.password_hash = password_hash
        self.updated_at = utcnow()

    def record_login(self) -> None:
        now = utcnow()
        self.last_login_at = now
        self.updated_at = now

    def deactivate(self) -> None:
        if not self.is_active:
            raise InvalidStateError("User is already deactivated")
        now = utcnow()
        self.deactivated_at = now
        self.updated_at = now

    def reactivate(self) -> None:
        if self.is_active:
            raise InvalidStateError("User is already active")
        self.deactivated_at = None
        self.updated_at = utcnow()

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, User):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)
