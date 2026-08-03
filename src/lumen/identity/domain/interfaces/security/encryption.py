from abc import ABC, abstractmethod


class ITokenEncryptor(ABC):
    @abstractmethod
    def encrypt(self, plaintext: str | None) -> str | None: ...

    @abstractmethod
    def decrypt(self, ciphertext: str | None) -> str | None: ...
