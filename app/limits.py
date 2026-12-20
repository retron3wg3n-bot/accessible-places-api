"""Limits on how often something can be tried, counted in the database."""

import hashlib
import ipaddress
from datetime import timedelta

from fastapi import HTTPException, Request
from sqlalchemy import case, delete, extract, func, select, update
from sqlalchemy.dialects.postgresql import insert

from app.config import settings
from app.db import DbSession
from app.models import RateLimit


def client_network(address: str) -> str:
    """What to count an IP address as.

    One home or server usually gets a whole IPv6 /64, with more addresses than anyone could
    block one at a time, so all of it counts as one.
    """
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return address
    if ip.version == 4:
        return str(ip)
    if ip.ipv4_mapped:
        return str(ip.ipv4_mapped)
    return str(ipaddress.ip_network((int(ip), 64), strict=False).network_address)


def client_key(action: str, request: Request) -> str:
    address = request.client.host if request.client else "unknown"
    # Behind a proxy, that is the proxy's own address, so it has to say who the visitor is. Two
    # copies of the header mean that the visitor sent one too, so trust neither.
    if settings.client_ip_header:
        values = request.headers.getlist(settings.client_ip_header)
        if len(values) == 1:
            address = values[0]
    return f"{action}:ip:{client_network(address)}"


def _hash(key: str) -> str:
    # Keeps emails and addresses out of the table in plain text, and makes every key fit.
    return hashlib.sha256(key.encode()).hexdigest()


def count_attempt(key: str, limit: int, window: timedelta, db: DbSession) -> None:
    """Count one attempt. Replies with a 429 if there have been more than limit in this window.

    Call this before doing the work. Counting afterwards would let many requests at the same
    moment all get through.
    """
    # Tidy up a few old rows. Rows that another request is using are skipped, not waited for.
    old = (
        select(RateLimit.key)
        .where(RateLimit.expires_at <= func.now())
        .limit(100)
        .with_for_update(skip_locked=True)
    )
    db.execute(
        delete(RateLimit).where(RateLimit.key.in_(old)),
        execution_options={"synchronize_session": False},
    )

    expired = RateLimit.expires_at <= func.now()
    statement = insert(RateLimit).values(key=_hash(key), attempts=1, expires_at=func.now() + window)
    statement = statement.on_conflict_do_update(
        index_elements=[RateLimit.key],
        set_={
            "attempts": case((expired, 1), else_=RateLimit.attempts + 1),
            "expires_at": case((expired, func.now() + window), else_=RateLimit.expires_at),
        },
    ).returning(RateLimit.attempts, func.ceil(extract("epoch", RateLimit.expires_at - func.now())))
    attempts, seconds_left = db.execute(statement).one()
    # Save it now. An error later in the request would undo it, and slow work would block others.
    db.commit()

    if attempts > limit:
        raise HTTPException(
            status_code=429,
            detail="Too many attempts. Try again later.",
            headers={"Retry-After": str(max(1, int(seconds_left)))},
        )


def uncount_attempt(key: str, db: DbSession) -> None:
    """Take back one attempt, for limits that only count failures."""
    db.execute(
        update(RateLimit)
        .where(RateLimit.key == _hash(key), RateLimit.attempts > 0)
        .values(attempts=RateLimit.attempts - 1),
        execution_options={"synchronize_session": False},
    )
    db.commit()
