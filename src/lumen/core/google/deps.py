from typing import Annotated

from fastapi import Depends

from lumen.core.config import Settings, get_settings
from lumen.core.deps import HttpClientDep
from lumen.core.google.client import GoogleClient


def get_google_client(
    http_client: HttpClientDep, settings: Annotated[Settings, Depends(get_settings)]
) -> GoogleClient:
    return GoogleClient(
        http_client, settings.google_client_id, settings.google_client_secret.get_secret_value()
    )


GoogleClientDep = Annotated[GoogleClient, Depends(get_google_client)]
