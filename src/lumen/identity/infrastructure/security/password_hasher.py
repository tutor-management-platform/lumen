import bcrypt

from lumen.identity.domain.interfaces.security import IPasswordHasher

MAX_BYTES = 72


def _prepare(raw_password: str) -> bytes:
    return raw_password.encode()[:MAX_BYTES]


class BcryptPasswordHasher(IPasswordHasher):
    def hash(self, raw_password: str) -> str:
        return bcrypt.hashpw(_prepare(raw_password), bcrypt.gensalt()).decode()

    def verify(self, raw_password: str, password_hash: str) -> bool:
        try:
            return bcrypt.checkpw(_prepare(raw_password), password_hash.encode())
        except ValueError:
            return False
