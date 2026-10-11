from lumen.core.schemas.base import BaseSchema
from lumen.identity.domain.enums import IntegrationPermission, OAuthProvider
from lumen.shared.domain.value_objects import Email


class IntegrationPermissionResponse(BaseSchema):
    permission: IntegrationPermission
    enabled: bool


class IntegrationResponse(BaseSchema):
    provider: OAuthProvider
    connected: bool
    account_email: Email | None
    permissions: list[IntegrationPermissionResponse]
