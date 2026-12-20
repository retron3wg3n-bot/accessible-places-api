"""Password hashing."""

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

# Argon2id with the library's recommended settings. It is slow and uses a lot of memory on purpose,
# so that guessing passwords from a stolen database is expensive. Each hash has its own random salt.
_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except VerifyMismatchError:
        return False
