from pydantic import BaseModel

from lumen.identity.domain.enums import IntegrationPermission, OAuthProvider
from lumen.shared.domain.value_objects import Email


class PermissionStatus(BaseModel):
    permission: IntegrationPermission
    enabled: bool


class IntegrationStatus(BaseModel):
    provider: OAuthProvider
    connected: bool
    account_email: Email | None
    permissions: list[PermissionStatus]


class IntegrationPermissionsChanged(BaseModel):
    provider: OAuthProvider
