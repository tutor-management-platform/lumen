import pytest
from cryptography.fernet import Fernet

from lumen.core.errors import InvalidStateError
from lumen.identity.infrastructure.security import FernetTokenEncryptor

KEY = "SNdLUf62447iFOPdMpivf3hxftozC0oCTYk7F-sboCI="


@pytest.fixture
def encryptor() -> FernetTokenEncryptor:
    return FernetTokenEncryptor(KEY)


@pytest.mark.parametrize(
    "token", ["ya29.a0-google-token", "", "żółć-токен"], ids=["token", "empty", "non-ascii"]
)
def test_decrypts_what_it_encrypted(encryptor, token):
    assert encryptor.decrypt(encryptor.encrypt(token)) == token


def test_hides_the_token_behind_a_fresh_ciphertext_every_time(encryptor):
    first = encryptor.encrypt("ya29.a0-google-token")

    assert "ya29.a0-google-token" not in first
    assert first != encryptor.encrypt("ya29.a0-google-token")


def test_passes_none_through_both_ways(encryptor):
    assert (encryptor.encrypt(None), encryptor.decrypt(None)) == (None, None)


@pytest.mark.parametrize("source", ["other-key", "garbage", "tampered"])
def test_rejects_a_ciphertext_it_did_not_produce(encryptor, source):
    if source == "other-key":
        ciphertext = FernetTokenEncryptor(Fernet.generate_key().decode()).encrypt("token")
    elif source == "garbage":
        ciphertext = "not-a-token"
    else:
        original = encryptor.encrypt("token")
        ciphertext = original[:-2] + ("AA" if original[-2:] != "AA" else "BB")

    with pytest.raises(InvalidStateError, match="could not be decrypted"):
        encryptor.decrypt(ciphertext)
