"""Database connection."""

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings

# pool_pre_ping replaces connections that died while idle, such as after a database restart. The
# timeout leaves time for a hosted database that sleeps when idle to wake up.
engine = create_engine(
    settings.database_url, pool_pre_ping=True, connect_args={"connect_timeout": 10}
)
SessionLocal = sessionmaker(engine)


def get_db() -> Iterator[Session]:
    """Give each request its own session, and always close it."""
    with SessionLocal() as session:
        yield session


# Endpoints ask for a session by giving a parameter this type.
DbSession = Annotated[Session, Depends(get_db)]
