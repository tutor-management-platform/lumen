from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import uuid4
from zoneinfo import ZoneInfo

from pydantic import TypeAdapter

from lumen.core.errors import InvalidStateError
from lumen.identity.domain.role import Role
from lumen.shared.domain.ids import UserId
from lumen.shared.domain.value_objects import Email, LocaleCode, PhoneNumber

DEFAULT_TIMEZONE = ZoneInfo("Europe/Warsaw")
DEFAULT_LOCALE = LocaleCode("en")

_email = TypeAdapter(Email)


def _now() -> datetime:
    return datetime.now(UTC)


@dataclass(slots=True, eq=False)
class User:
    id: UserId
    email: str
    password_hash: str | None
    full_name: str
    role: Role
    timezone: ZoneInfo = DEFAULT_TIMEZONE
    locale: LocaleCode = DEFAULT_LOCALE
    phone: PhoneNumber | None = None
    avatar_url: str | None = None
    bio: str | None = None
    deactivated_at: datetime | None = None
    last_login_at: datetime | None = None
    token_version: int = 0
    created_at: datetime = field(default_factory=_now)
    updated_at: datetime = field(default_factory=_now)

    @classmethod
    def create(cls, email: str, password_hash: str | None, full_name: str, role: Role) -> "User":
        now = _now()
        return cls(
            id=UserId(uuid4()),
            email=_email.validate_python(email),
            password_hash=password_hash,
            full_name=full_name,
            role=role,
            created_at=now,
            updated_at=now,
        )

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
        self.updated_at = _now()

    def change_password(self, password_hash: str) -> None:
        self.password_hash = password_hash
        self.token_version += 1
        self.updated_at = _now()

    def record_login(self) -> None:
        self.last_login_at = _now()
        self.updated_at = self.last_login_at

    def deactivate(self) -> None:
        if not self.is_active:
            raise InvalidStateError("User is already deactivated")
        self.deactivated_at = _now()
        self.updated_at = self.deactivated_at

    def reactivate(self) -> None:
        if self.is_active:
            raise InvalidStateError("User is already active")
        self.deactivated_at = None
        self.updated_at = _now()

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, User):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)
