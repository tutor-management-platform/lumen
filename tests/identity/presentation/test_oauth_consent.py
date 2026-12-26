from datetime import UTC, datetime

from lumen.identity.presentation.oauth_consent import token_expiry


class TestTokenExpiry:
    # GIVEN an answer with an expiry as a number of seconds
    # WHEN the expiry is read
    # THEN it is this moment in UTC
    def test_reads_the_expiry_as_an_aware_instant(self):
        assert token_expiry({"expires_at": 1785000000}) == datetime.fromtimestamp(1785000000, UTC)

    # GIVEN an answer without an expiry
    # WHEN the expiry is read
    # THEN there is none
    def test_answers_none_without_an_expiry(self):
        assert token_expiry({"access_token": "ya29.fresh"}) is None
