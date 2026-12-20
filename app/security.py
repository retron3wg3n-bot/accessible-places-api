"""Password hashing and login tokens."""

import secrets
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from threading import BoundedSemaphore

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import HTTPException

from app.config import settings

# Argon2id with the library's recommended settings. It is slow and uses a lot of memory on purpose,
# so that guessing passwords from a stolen database is expensive. Each hash has its own random salt.
_hasher = PasswordHasher()

# Each hash uses 64 MB of memory, so without a limit, many logins at once crash a small server.
_hash_slots = BoundedSemaphore(2)
HASH_WAIT_SECONDS = 5


@contextmanager
def _hash_slot() -> Iterator[None]:
    """Wait for a turn to hash. Replies with a 503 if that takes too long."""
    if not _hash_slots.acquire(timeout=HASH_WAIT_SECONDS):
        raise HTTPException(
            status_code=503, detail="Too busy. Try again soon.", headers={"Retry-After": "5"}
        )
    try:
        yield
    finally:
        _hash_slots.release()


def hash_password(password: str) -> str:
    with _hash_slot():
        return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    with _hash_slot():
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
