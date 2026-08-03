from cryptography.fernet import Fernet, InvalidToken

from lumen.core.errors import InvalidStateError
from lumen.identity.domain.interfaces.security import ITokenEncryptor


class FernetTokenEncryptor(ITokenEncryptor):
    def __init__(self, key: str) -> None:
        self.fernet = Fernet(key)

    def encrypt(self, plaintext: str | None) -> str | None:
        if plaintext is None:
            return None
        return self.fernet.encrypt(plaintext.encode()).decode()

    def decrypt(self, ciphertext: str | None) -> str | None:
        if ciphertext is None:
            return None
        try:
            return self.fernet.decrypt(ciphertext.encode()).decode()
        except InvalidToken as error:
            raise InvalidStateError("Stored provider token could not be decrypted") from error
