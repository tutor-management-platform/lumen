from enum import StrEnum
from zoneinfo import ZoneInfo

from pydantic import AwareDatetime, ConfigDict, Field
from uuid6 import uuid7

from lumen.core.errors import InvalidInputError, InvalidStateError
from lumen.shared.domain.ids import UserId
from lumen.shared.domain.mixins import TimestampMixin, utcnow
from lumen.shared.domain.value_objects import Email, LocaleCode, Money, PhoneNumber

MAX_AVATAR_BYTES = 5 * 1024 * 1024
AVATAR_EXTENSIONS = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/gif": ".gif",
}


class Role(StrEnum):
    TUTOR = "TUTOR"
    STUDENT = "STUDENT"


def avatar_mime_type(content_type: str, size_bytes: int) -> str:
    mime_type = content_type.split(";", 1)[0].strip().lower()
    if mime_type not in AVATAR_EXTENSIONS:
        raise InvalidInputError(f"Unsupported avatar type: {content_type}")
    if not 0 < size_bytes <= MAX_AVATAR_BYTES:
        raise InvalidInputError(
            f"Avatar size must be between 1 and {MAX_AVATAR_BYTES} bytes, got {size_bytes}"
        )
    return mime_type


class User(TimestampMixin):
    model_config = ConfigDict(from_attributes=True)

    id: UserId = Field(default_factory=lambda: UserId(uuid7()))
    email: Email
    password_hash: str | None
    full_name: str = Field(min_length=1, max_length=150)
    role: Role
    timezone: ZoneInfo = ZoneInfo("Europe/Warsaw")
    locale: LocaleCode = "en"
    phone: PhoneNumber | None = None
    avatar_key: str | None = None
    bio: str | None = None
    deactivated_at: AwareDatetime | None = None
    last_login_at: AwareDatetime | None = None
    token_version: int = 0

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
        bio: str | None,
        timezone: ZoneInfo,
        locale: LocaleCode,
    ) -> None:
        self.full_name = full_name
        self.phone = phone
        self.bio = bio
        self.timezone = timezone
        self.locale = locale
        self.updated_at = utcnow()

    @property
    def avatar_prefix(self) -> str:
        return f"avatars/{self.id}"

    def change_avatar(self, key: str | None) -> str | None:
        previous = self.avatar_key
        self.avatar_key = key
        self.updated_at = utcnow()
        return previous

    def change_password(self, password_hash: str) -> None:
        self.password_hash = password_hash
        self.updated_at = utcnow()

    def reset_password(self, password_hash: str) -> None:
        self.change_password(password_hash)
        self.token_version += 1

    def revoke_credentials(self) -> None:
        self.password_hash = None
        self.token_version += 1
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


class TutorProfile(TimestampMixin):
    model_config = ConfigDict(from_attributes=True)

    user_id: UserId
    default_lesson_price: Money | None = None

    def update_pricing(self, default_lesson_price: Money | None) -> None:
        self.default_lesson_price = default_lesson_price
        self.updated_at = utcnow()

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, TutorProfile):
            return NotImplemented
        return self.user_id == other.user_id

    def __hash__(self) -> int:
        return hash(self.user_id)
