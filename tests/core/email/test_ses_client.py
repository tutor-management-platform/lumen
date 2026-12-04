import traceback

import pytest
from botocore.exceptions import ClientError, EndpointConnectionError

from lumen.core.email import SesClient
from lumen.core.errors import ExternalServiceError


class FakeBotoClient:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.calls: list[dict[str, object]] = []

    async def send_email(self, **kwargs):
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return {"MessageId": "0100018f-test"}


async def send(client: SesClient) -> None:
    await client.send_email(
        sender="Lumen <no-reply@lumenapp.lol>",
        to="anna@example.com",
        subject="Ірина invited you",
        text="Open the link",
        html="<p>Open the link</p>",
    )


async def test_sends_one_simple_utf8_message(settings):
    boto = FakeBotoClient()

    await send(SesClient(settings, boto))

    assert boto.calls == [
        {
            "FromEmailAddress": "Lumen <no-reply@lumenapp.lol>",
            "Destination": {"ToAddresses": ["anna@example.com"]},
            "Content": {
                "Simple": {
                    "Subject": {"Data": "Ірина invited you", "Charset": "UTF-8"},
                    "Body": {
                        "Text": {"Data": "Open the link", "Charset": "UTF-8"},
                        "Html": {"Data": "<p>Open the link</p>", "Charset": "UTF-8"},
                    },
                }
            },
        }
    ]


async def test_a_rejected_message_raises_with_the_ses_error_code(settings):
    rejected = ClientError(
        {"Error": {"Code": "MessageRejected", "Message": "Email address is not verified."}},
        "SendEmail",
    )

    with pytest.raises(ExternalServiceError, match="MessageRejected"):
        await send(SesClient(settings, FakeBotoClient(rejected)))


async def test_a_lost_connection_raises_external_service_error(settings):
    lost = EndpointConnectionError(endpoint_url="https://email.eu-central-1.amazonaws.com")

    with pytest.raises(ExternalServiceError, match="EndpointConnectionError"):
        await send(SesClient(settings, FakeBotoClient(lost)))


async def test_a_timeout_raises_external_service_error(settings):
    with pytest.raises(ExternalServiceError, match="TimeoutError"):
        await send(SesClient(settings, FakeBotoClient(TimeoutError())))


async def test_opens_its_own_ses_v2_client_in_the_configured_region(settings):
    async with SesClient(settings) as client:
        assert client._client is not None
        assert client._client.meta.service_model.service_name == "sesv2"
        assert client._client.meta.region_name == "eu-central-1"


async def test_uses_a_given_client_instead_of_opening_one(settings):
    boto = FakeBotoClient()

    async with SesClient(settings, boto) as client:
        await send(client)

    assert len(boto.calls) == 1


async def test_refuses_to_send_before_it_is_opened(settings):
    with pytest.raises(RuntimeError):
        await send(SesClient(settings))


async def test_the_raised_error_does_not_carry_the_ses_message(settings):
    rejected = ClientError(
        {
            "Error": {
                "Code": "MessageRejected",
                "Message": "Email address is not verified: bob@example.org",
            }
        },
        "SendEmail",
    )

    with pytest.raises(ExternalServiceError) as caught:
        await send(SesClient(settings, FakeBotoClient(rejected)))

    assert "bob@example.org" not in "".join(traceback.format_exception(caught.value))
