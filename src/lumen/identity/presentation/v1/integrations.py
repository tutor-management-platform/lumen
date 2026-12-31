import logging
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Request, status
from starlette.responses import RedirectResponse

from lumen.core.deps import UowDep
from lumen.identity.domain.oauth import IntegrationPermission, OAuthProvider
from lumen.identity.presentation.dependencies.adapters import SettingsDep
from lumen.identity.presentation.dependencies.guards import CurrentTutorId
from lumen.identity.presentation.dependencies.integrations import (
    ConsentClientsDep,
    DisableIntegrationPermissionUseCaseDep,
    IntegrationCatalogDep,
    LinkProviderAccountUseCaseDep,
    ListIntegrationsUseCaseDep,
)
from lumen.identity.presentation.schemas import IntegrationResponse
from lumen.identity.presentation.v1.oauth import failure_redirect, redirect_to
from lumen.shared.domain.ids import UserId
from lumen.shared.errors import InvalidStateError

log = logging.getLogger(__name__)

router = APIRouter(prefix="/integrations", tags=["integrations"])

CALLBACK_ROUTE = "integration_callback"
CONSENT_SESSION_KEY = "integration_consent_{provider}"


@router.get("")
async def list_integrations(
    tutor_id: CurrentTutorId, use_case: ListIntegrationsUseCaseDep
) -> list[IntegrationResponse]:
    return [IntegrationResponse.model_validate(item) for item in await use_case(tutor_id)]


@router.get(
    "/{provider}/connect", status_code=status.HTTP_302_FOUND, response_class=RedirectResponse
)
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

    request.session[CONSENT_SESSION_KEY.format(provider=provider)] = {
        "user_id": str(tutor_id),
        "scope": scope,
    }
    return response


@router.get(
    "/{provider}/callback",
    name=CALLBACK_ROUTE,
    status_code=status.HTTP_302_FOUND,
    response_class=RedirectResponse,
)
async def integration_callback(
    request: Request,
    provider: OAuthProvider,
    clients: ConsentClientsDep,
    use_case: LinkProviderAccountUseCaseDep,
    uow: UowDep,
    settings: SettingsDep,
) -> RedirectResponse:
    consent = request.session.pop(CONSENT_SESSION_KEY.format(provider=provider), None)
    try:
        if consent is None:
            raise InvalidStateError("No integration consent is in progress")
        info = await clients[provider].complete(request)
        await use_case(UserId(UUID(consent["user_id"])), info, consent["scope"])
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
