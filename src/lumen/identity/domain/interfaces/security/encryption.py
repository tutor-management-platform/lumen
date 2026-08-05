from abc import abstractmethod
from typing import Protocol


class TokenEncryptor(Protocol):
    @abstractmethod
    def encrypt(self, plaintext: str | None) -> str | None: ...

    @abstractmethod
    def decrypt(self, ciphertext: str | None) -> str | None: ...
