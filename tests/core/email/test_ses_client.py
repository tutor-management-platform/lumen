import traceback

import pytest
from botocore.exceptions import ClientError, EndpointConnectionError

from lumen.core.email import SesClient
from lumen.shared.errors import ExternalServiceError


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


# GIVEN a message with a subject that is not in Latin letters
# WHEN it is sent
# THEN SES gets one simple message with every part marked as UTF-8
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


# GIVEN an SES request that is refused, loses the connection or times out
# WHEN a message is sent
# THEN the error names the code of the failure and does not contain the address from the answer
@pytest.mark.parametrize(
    ("error", "named"),
    [
        (
            ClientError(
                {
                    "Error": {
                        "Code": "MessageRejected",
                        "Message": "Email address is not verified: bob@example.org",
                    }
                },
                "SendEmail",
            ),
            "MessageRejected",
        ),
        (
            EndpointConnectionError(endpoint_url="https://email.eu-central-1.amazonaws.com"),
            "EndpointConnectionError",
        ),
        (TimeoutError(), "TimeoutError"),
    ],
    ids=["rejected", "connection-lost", "timeout"],
)
async def test_maps_a_failed_send_to_its_error_code_only(settings, error, named):
    with pytest.raises(ExternalServiceError, match=named) as caught:
        await send(SesClient(settings, FakeBotoClient(error)))

    assert "bob@example.org" not in "".join(traceback.format_exception(caught.value))


# GIVEN the settings of the application
# WHEN the client is opened without a ready boto client
# THEN it opens an SES v2 client in the configured region
async def test_opens_its_own_ses_v2_client_in_the_configured_region(settings):
    async with SesClient(settings) as client:
        assert client._client is not None
        assert client._client.meta.service_model.service_name == "sesv2"
        assert client._client.meta.region_name == "eu-central-1"


# GIVEN a ready boto client
# WHEN the SES client is opened with it and sends a message
# THEN the message goes through the given client
async def test_uses_a_given_client_instead_of_opening_one(settings):
    boto = FakeBotoClient()

    async with SesClient(settings, boto) as client:
        await send(client)

    assert len(boto.calls) == 1


# GIVEN an SES client that is not opened
# WHEN a message is sent
# THEN an error is raised
async def test_refuses_to_send_before_it_is_opened(settings):
    with pytest.raises(RuntimeError):
        await send(SesClient(settings))
