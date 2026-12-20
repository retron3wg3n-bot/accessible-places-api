"""Shared test setup."""

import pytest
from sqlalchemy.orm import Session

from app.db import engine
from app.models import Base


@pytest.fixture
def db():
    """A session on the real database, whose changes are all undone after the test.

    PostgreSQL can roll back CREATE TABLE too, so the tables never outlive the test.
    """
    with engine.connect() as connection:
        transaction = connection.begin()
        Base.metadata.create_all(connection)
        # Savepoints let a test call commit() or rollback() without ending the outer transaction.
        with Session(connection, join_transaction_mode="create_savepoint") as session:
            yield session
        transaction.rollback()
