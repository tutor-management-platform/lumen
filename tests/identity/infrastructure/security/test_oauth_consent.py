from datetime import UTC, datetime

from lumen.identity.infrastructure.security.oauth_consent import token_expiry


class TestTokenExpiry:
    def test_reads_the_expiry_as_an_aware_instant(self):
        assert token_expiry({"expires_at": 1785000000}) == datetime.fromtimestamp(1785000000, UTC)

    def test_answers_none_without_an_expiry(self):
        assert token_expiry({"access_token": "ya29.fresh"}) is None
