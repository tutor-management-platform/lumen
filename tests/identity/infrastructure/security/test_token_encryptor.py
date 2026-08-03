import pytest
from cryptography.fernet import Fernet

from lumen.core.errors import InvalidStateError
from lumen.identity.infrastructure.security import FernetTokenEncryptor

KEY = "SNdLUf62447iFOPdMpivf3hxftozC0oCTYk7F-sboCI="


@pytest.fixture
def encryptor() -> FernetTokenEncryptor:
    return FernetTokenEncryptor(KEY)


class TestRoundTrip:
    def test_returns_the_original_token(self, encryptor):
        assert (
            encryptor.decrypt(encryptor.encrypt("ya29.a0-google-token")) == "ya29.a0-google-token"
        )

    def test_survives_an_empty_string(self, encryptor):
        assert encryptor.decrypt(encryptor.encrypt("")) == ""

    def test_survives_non_ascii(self, encryptor):
        assert encryptor.decrypt(encryptor.encrypt("żółć-токен")) == "żółć-токен"


class TestEncrypt:
    def test_hides_the_token(self, encryptor):
        assert "ya29.a0-google-token" not in encryptor.encrypt("ya29.a0-google-token")

    def test_produces_a_different_ciphertext_every_time(self, encryptor):
        assert encryptor.encrypt("same") != encryptor.encrypt("same")

    def test_passes_none_through(self, encryptor):
        assert encryptor.encrypt(None) is None


class TestDecrypt:
    def test_passes_none_through(self, encryptor):
        assert encryptor.decrypt(None) is None

    def test_rejects_a_ciphertext_from_another_key(self, encryptor):
        stranger = FernetTokenEncryptor(Fernet.generate_key().decode())

        with pytest.raises(InvalidStateError, match="could not be decrypted"):
            encryptor.decrypt(stranger.encrypt("token"))

    @pytest.mark.parametrize("ciphertext", ["", "not-a-token", "gAAAAA-tampered"])
    def test_rejects_a_value_it_did_not_produce(self, encryptor, ciphertext):
        with pytest.raises(InvalidStateError):
            encryptor.decrypt(ciphertext)

    def test_rejects_a_tampered_ciphertext(self, encryptor):
        ciphertext = encryptor.encrypt("token")
        tampered = ciphertext[:-2] + ("AA" if ciphertext[-2:] != "AA" else "BB")

        with pytest.raises(InvalidStateError):
            encryptor.decrypt(tampered)


class TestKey:
    def test_rejects_a_key_fernet_cannot_use(self):
        with pytest.raises(ValueError, match="Fernet key"):
            FernetTokenEncryptor("not-a-key")
