import logging
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Request, status
from starlette.responses import RedirectResponse

from lumen.core.errors import InvalidStateError
from lumen.identity.domain.enums import IntegrationPermission, OAuthProvider
from lumen.identity.presentation.api.dependencies import (
    ConsentClientsDep,
    CurrentTutorId,
    DisableIntegrationPermissionUseCaseDep,
    IntegrationCatalogDep,
    LinkProviderAccountUseCaseDep,
    ListIntegrationsUseCaseDep,
    SettingsDep,
    UowDep,
)
from lumen.identity.presentation.api.schemas.integration import IntegrationResponse
from lumen.identity.presentation.api.v1.oauth import failure_redirect, redirect_to
from lumen.shared.domain.ids import UserId

log = logging.getLogger(__name__)

router = APIRouter(prefix="/integrations", tags=["integrations"])

CALLBACK_ROUTE = "integration_callback"
LINK_SESSION_KEY = "oauth_link_user_id"
LINK_SCOPE_KEY = "oauth_link_scope"


@router.get("")
async def list_integrations(
    tutor_id: CurrentTutorId, use_case: ListIntegrationsUseCaseDep
) -> list[IntegrationResponse]:
    return [IntegrationResponse.model_validate(item) for item in await use_case(tutor_id)]


@router.get("/{provider}/connect")
async def connect_integration(
    request: Request,
    provider: OAuthProvider,
    tutor_id: CurrentTutorId,
    clients: ConsentClientsDep,
    catalog: IntegrationCatalogDep,
    settings: SettingsDep,
    permission: Annotated[list[IntegrationPermission] | None, Query()] = None,
) -> RedirectResponse:
    integration = catalog.get(provider)
    scope = integration.consent_scope(permission or integration.permissions)
    template = settings.oauth_integration_redirect_uri
    redirect_uri = (
        template.format(provider=provider)
        if template
        else str(request.url_for(CALLBACK_ROUTE, provider=provider))
    )
    try:
        response = await clients[provider].start_consent(request, redirect_uri, scope)
    except Exception as error:
        log.warning("Could not start the %s consent", provider, exc_info=True)
        return failure_redirect(settings.oauth_meet_redirect_url, error)

    request.session[LINK_SESSION_KEY] = str(tutor_id)
    request.session[LINK_SCOPE_KEY] = scope
    return response


@router.get("/{provider}/callback", name=CALLBACK_ROUTE)
async def integration_callback(
    request: Request,
    provider: OAuthProvider,
    clients: ConsentClientsDep,
    use_case: LinkProviderAccountUseCaseDep,
    uow: UowDep,
    settings: SettingsDep,
) -> RedirectResponse:
    tutor_id = request.session.pop(LINK_SESSION_KEY, None)
    requested_scope = request.session.pop(LINK_SCOPE_KEY, "")
    try:
        if tutor_id is None:
            raise InvalidStateError("No integration consent is in progress")
        info = await clients[provider].complete(request)
        await use_case(UserId(UUID(tutor_id)), info, requested_scope)
    except Exception as error:
        await uow.rollback()
        log.warning("The %s consent failed", provider, exc_info=True)
        return failure_redirect(settings.oauth_meet_redirect_url, error)
    return redirect_to(settings.oauth_meet_redirect_url, connected=provider)


@router.delete("/{provider}/permissions/{permission}", status_code=status.HTTP_204_NO_CONTENT)
async def disable_integration_permission(
    provider: OAuthProvider,
    permission: IntegrationPermission,
    tutor_id: CurrentTutorId,
    use_case: DisableIntegrationPermissionUseCaseDep,
) -> None:
    await use_case(tutor_id, provider, permission)
