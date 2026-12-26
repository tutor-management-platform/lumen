from collections.abc import Mapping
from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.core.config import Settings
from lumen.core.deps import UowDep
from lumen.core.google import GoogleClient
from lumen.core.google.deps import GoogleClientDep
from lumen.core.outbox.deps import OutboxDep
from lumen.core.zoom.deps import ZoomClientDep
from lumen.identity.application.integrations import (
    DisableIntegrationPermissionUseCase,
    GetProviderAccessTokenUseCase,
    IntegrationCatalog,
    LinkProviderAccountUseCase,
    ListIntegrationsUseCase,
)
from lumen.identity.application.ports import ProviderTokenRefresher, ProviderTokenRevoker
from lumen.identity.domain.oauth import IntegrationPermission, OAuthProvider
from lumen.identity.infrastructure.oauth import OAuthTokenRefresher
from lumen.identity.presentation.dependencies.adapters import (
    GoogleOAuthClientDep,
    OAuthConnectionRepositoryDep,
    SettingsDep,
    ZoomOAuthClientDep,
    get_oauth_connection_repository,
    get_token_encryptor,
)
from lumen.identity.presentation.oauth_consent import OAuthConsentClient


def get_link_provider_account_use_case(
    uow: UowDep, oauth_connection_repo: OAuthConnectionRepositoryDep, outbox: OutboxDep
) -> LinkProviderAccountUseCase:
    return LinkProviderAccountUseCase(uow, oauth_connection_repo, outbox)


LinkProviderAccountUseCaseDep = Annotated[
    LinkProviderAccountUseCase, Depends(get_link_provider_account_use_case)
]


def get_integration_catalog(settings: SettingsDep) -> IntegrationCatalog:
    return IntegrationCatalog.build(settings)


IntegrationCatalogDep = Annotated[IntegrationCatalog, Depends(get_integration_catalog)]


def get_token_refreshers(
    google: GoogleClientDep, zoom: ZoomClientDep
) -> Mapping[OAuthProvider, ProviderTokenRefresher]:
    return {
        OAuthProvider.GOOGLE: OAuthTokenRefresher(google),
        OAuthProvider.ZOOM: OAuthTokenRefresher(zoom),
    }


TokenRefreshersDep = Annotated[
    Mapping[OAuthProvider, ProviderTokenRefresher], Depends(get_token_refreshers)
]


def get_google_access_token_use_case(
    oauth_connection_repo: OAuthConnectionRepositoryDep,
    token_refreshers: TokenRefreshersDep,
    catalog: IntegrationCatalogDep,
) -> GetProviderAccessTokenUseCase:
    return GetProviderAccessTokenUseCase(
        oauth_connection_repo,
        token_refreshers[OAuthProvider.GOOGLE],
        OAuthProvider.GOOGLE,
        catalog.get(OAuthProvider.GOOGLE).scopes_of(IntegrationPermission.MEET),
    )


GetGoogleAccessTokenUseCaseDep = Annotated[
    GetProviderAccessTokenUseCase, Depends(get_google_access_token_use_case)
]


def get_zoom_access_token_use_case(
    oauth_connection_repo: OAuthConnectionRepositoryDep,
    token_refreshers: TokenRefreshersDep,
    catalog: IntegrationCatalogDep,
) -> GetProviderAccessTokenUseCase:
    return GetProviderAccessTokenUseCase(
        oauth_connection_repo,
        token_refreshers[OAuthProvider.ZOOM],
        OAuthProvider.ZOOM,
        catalog.get(OAuthProvider.ZOOM).scopes_of(IntegrationPermission.ZOOM_MEETING),
    )


GetZoomAccessTokenUseCaseDep = Annotated[
    GetProviderAccessTokenUseCase, Depends(get_zoom_access_token_use_case)
]


def get_google_calendar_token_use_case(
    session: AsyncSession, google: GoogleClient, settings: Settings
) -> GetProviderAccessTokenUseCase:
    return GetProviderAccessTokenUseCase(
        get_oauth_connection_repository(session, get_token_encryptor(settings)),
        OAuthTokenRefresher(google),
        OAuthProvider.GOOGLE,
        get_integration_catalog(settings)
        .get(OAuthProvider.GOOGLE)
        .scopes_of(IntegrationPermission.CALENDAR),
    )


def get_consent_clients(
    google: GoogleOAuthClientDep, zoom: ZoomOAuthClientDep
) -> Mapping[OAuthProvider, OAuthConsentClient]:
    return {OAuthProvider.GOOGLE: google, OAuthProvider.ZOOM: zoom}


ConsentClientsDep = Annotated[
    Mapping[OAuthProvider, OAuthConsentClient], Depends(get_consent_clients)
]


def get_token_revokers(
    google: GoogleClientDep, zoom: ZoomClientDep
) -> Mapping[OAuthProvider, ProviderTokenRevoker]:
    return {OAuthProvider.GOOGLE: google, OAuthProvider.ZOOM: zoom}


TokenRevokersDep = Annotated[
    Mapping[OAuthProvider, ProviderTokenRevoker], Depends(get_token_revokers)
]


def get_list_integrations_use_case(
    oauth_connection_repo: OAuthConnectionRepositoryDep, catalog: IntegrationCatalogDep
) -> ListIntegrationsUseCase:
    return ListIntegrationsUseCase(oauth_connection_repo, catalog)


ListIntegrationsUseCaseDep = Annotated[
    ListIntegrationsUseCase, Depends(get_list_integrations_use_case)
]


def get_disable_integration_permission_use_case(
    uow: UowDep,
    oauth_connection_repo: OAuthConnectionRepositoryDep,
    catalog: IntegrationCatalogDep,
    token_revokers: TokenRevokersDep,
    outbox: OutboxDep,
) -> DisableIntegrationPermissionUseCase:
    return DisableIntegrationPermissionUseCase(
        uow, oauth_connection_repo, catalog, token_revokers, outbox
    )


DisableIntegrationPermissionUseCaseDep = Annotated[
    DisableIntegrationPermissionUseCase, Depends(get_disable_integration_permission_use_case)
]
