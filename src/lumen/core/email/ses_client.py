from __future__ import annotations

import asyncio
from contextlib import AsyncExitStack
from types import TracebackType
from typing import TYPE_CHECKING, Self

import aioboto3
from aiobotocore.config import AioConfig
from botocore.exceptions import BotoCoreError, ClientError

from lumen.core.config import Settings
from lumen.shared.errors import ExternalServiceError

if TYPE_CHECKING:
    from types_aiobotocore_sesv2 import SESV2Client
    from types_aiobotocore_sesv2.type_defs import ContentTypeDef


def _content(value: str) -> ContentTypeDef:
    return {"Data": value, "Charset": "UTF-8"}


def _reason(error: Exception) -> str:
    if isinstance(error, ClientError):
        return str(error.response.get("Error", {}).get("Code", "ClientError"))
    return type(error).__name__


class SesClient:
    def __init__(self, settings: Settings, client: SESV2Client | None = None) -> None:
        self._settings = settings
        self._client = client
        self._stack = AsyncExitStack()

    async def __aenter__(self) -> Self:
        if self._client is None:
            self._client = await self._stack.enter_async_context(
                aioboto3.Session().client(
                    "sesv2",
                    region_name=self._settings.ses_region,
                    config=AioConfig(
                        retries={"max_attempts": 3, "mode": "standard"},
                        connect_timeout=5,
                        read_timeout=10,
                    ),
                )
            )
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        await self._stack.aclose()

    async def send_email(self, *, sender: str, to: str, subject: str, text: str, html: str) -> None:
        if self._client is None:
            raise RuntimeError("SesClient has not been opened")

        try:
            async with asyncio.timeout(15):
                await self._client.send_email(
                    FromEmailAddress=sender,
                    Destination={"ToAddresses": [to]},
                    Content={
                        "Simple": {
                            "Subject": _content(subject),
                            "Body": {"Text": _content(text), "Html": _content(html)},
                        }
                    },
                )
        except (ClientError, BotoCoreError, TimeoutError) as error:
            raise ExternalServiceError(_reason(error)) from None
