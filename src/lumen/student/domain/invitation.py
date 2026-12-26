import hashlib
import secrets
from datetime import timedelta

from pydantic import AwareDatetime, ConfigDict, Field
from uuid6 import uuid7

from lumen.core.errors import InvalidStateError
from lumen.shared.domain.enums import CaseInsensitiveStrEnum
from lumen.shared.domain.ids import StudentInvitationId, UserId
from lumen.shared.domain.mixins import TimestampMixin, VersionMixin, utcnow
from lumen.shared.domain.value_objects import Email

INVITATION_LIFETIME = timedelta(days=7)


class InvitationStatus(CaseInsensitiveStrEnum):
    PENDING = "PENDING"
    ACCEPTED = "ACCEPTED"
    DECLINED = "DECLINED"
    REVOKED = "REVOKED"


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _new_token() -> tuple[str, str]:
    token = secrets.token_urlsafe(32)
    return token, hash_token(token)


def _expiry() -> AwareDatetime:
    return utcnow() + INVITATION_LIFETIME


class StudentInvitation(TimestampMixin, VersionMixin):
    model_config = ConfigDict(from_attributes=True)

    id: StudentInvitationId = Field(default_factory=lambda: StudentInvitationId(uuid7()))
    tutor_id: UserId
    email: Email
    token_hash: str
    status: InvitationStatus = InvitationStatus.PENDING
    expires_at: AwareDatetime = Field(default_factory=_expiry)
    last_sent_at: AwareDatetime | None = None
    send_failed_at: AwareDatetime | None = None
    responded_at: AwareDatetime | None = None

    @classmethod
    def issue(cls, tutor_id: UserId, email: str) -> "StudentInvitation":
        return cls(tutor_id=tutor_id, email=email, token_hash=_new_token()[1])

    @property
    def is_expired(self) -> bool:
        return self.status is InvitationStatus.PENDING and utcnow() >= self.expires_at

    @property
    def is_open(self) -> bool:
        return self.status is InvitationStatus.PENDING and not self.is_expired

    def renew(self) -> None:
        if self.status is not InvitationStatus.PENDING:
            raise InvalidStateError("Invitation is no longer open")
        if not self.is_expired and self.send_failed_at is None:
            raise InvalidStateError("Invitation is already on its way")
        self.token_hash = _new_token()[1]
        now = utcnow()
        self.expires_at = now + INVITATION_LIFETIME
        self.last_sent_at = None
        self.send_failed_at = None
        self.updated_at = now

    def new_link(self) -> str:
        token, self.token_hash = _new_token()
        return token

    def mark_sent(self) -> None:
        now = utcnow()
        self.last_sent_at = now
        self.send_failed_at = None
        self.updated_at = now

    def mark_send_failed(self) -> None:
        now = utcnow()
        self.send_failed_at = now
        self.updated_at = now

    def accept(self) -> None:
        self._answer(InvitationStatus.ACCEPTED)

    def decline(self) -> None:
        self._answer(InvitationStatus.DECLINED)

    def revoke(self) -> None:
        if self.status is not InvitationStatus.PENDING:
            raise InvalidStateError("Invitation is no longer open")
        self._close(InvitationStatus.REVOKED)

    def _answer(self, status: InvitationStatus) -> None:
        if not self.is_open:
            raise InvalidStateError("Invitation is no longer open")
        self._close(status)

    def _close(self, status: InvitationStatus) -> None:
        now = utcnow()
        self.status = status
        self.responded_at = now
        self.updated_at = now

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, StudentInvitation):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)
