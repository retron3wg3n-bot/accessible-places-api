"""Password hashing and login tokens."""

import secrets
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from app.config import settings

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


# Checked when an email has no account. Its password is random and thrown away, so nothing matches.
DUMMY_HASH = hash_password(secrets.token_hex(32))


def create_access_token(user_id: int) -> str:
    """A signed token saying who the user is, until it expires.

    Anyone can read what's inside a token, so never put anything private in it.
    """
    now = datetime.now(UTC)
    claims = {
        "sub": str(user_id),
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_minutes),
    }
    return jwt.encode(claims, settings.jwt_secret.get_secret_value(), algorithm="HS256")


def read_access_token(token: str) -> int | None:
    """The user ID in a token, or None if the token isn't valid."""
    try:
        claims = jwt.decode(
            token,
            settings.jwt_secret.get_secret_value(),
            # Never trust the algorithm named in the token itself: it could say "none".
            algorithms=["HS256"],
            options={"require": ["sub", "exp"]},
        )
        return int(claims["sub"])
    except (jwt.InvalidTokenError, ValueError):
        return None
