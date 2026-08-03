from lumen.identity.infrastructure.security import BcryptPasswordHasher


class TestPasswordHasher:
    hasher = BcryptPasswordHasher()

    def test_accepts_the_original_password(self):
        assert self.hasher.verify("s3cret!", self.hasher.hash("s3cret!"))

    def test_rejects_a_wrong_password(self):
        assert not self.hasher.verify("wrong", self.hasher.hash("s3cret!"))

    def test_never_stores_the_password_itself(self):
        assert "s3cret!" not in self.hasher.hash("s3cret!")

    def test_salts_every_hash(self):
        assert self.hasher.hash("s3cret!") != self.hasher.hash("s3cret!")

    def test_produces_a_bcrypt_hash(self):
        assert self.hasher.hash("s3cret!").startswith("$2b$")

    def test_truncates_at_the_bcrypt_limit_as_spring_did(self):
        long_password = "a" * 100

        assert self.hasher.verify("a" * 72, self.hasher.hash(long_password))

    def test_rejects_a_hash_it_did_not_produce(self):
        assert not self.hasher.verify("s3cret!", "not-a-bcrypt-hash")
