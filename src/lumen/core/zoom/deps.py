from typing import Annotated

from fastapi import Depends

from lumen.core.config import Settings, get_settings
from lumen.core.deps import HttpClientDep
from lumen.core.zoom.client import ZoomClient


def get_zoom_client(
    http_client: HttpClientDep, settings: Annotated[Settings, Depends(get_settings)]
) -> ZoomClient:
    return ZoomClient(
        http_client, settings.zoom_client_id, settings.zoom_client_secret.get_secret_value()
    )


ZoomClientDep = Annotated[ZoomClient, Depends(get_zoom_client)]
