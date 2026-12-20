"""Shared test setup.

The tests use their own database, so they never touch the data you develop with. Its tables are
created by the migrations, not from the models, so every test run checks the migrations too.
"""

from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, make_url, text
from sqlalchemy.orm import Session

from app.config import settings


@pytest.fixture(scope="session")
def test_engine():
    """An empty test database, recreated for each test run."""
    main_url = make_url(settings.database_url)
    test_url = main_url.set(database=f"{main_url.database}_test")

    # CREATE DATABASE can't run inside a transaction.
    admin = create_engine(main_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(f'DROP DATABASE IF EXISTS "{test_url.database}" WITH (FORCE)'))
        connection.execute(text(f'CREATE DATABASE "{test_url.database}"'))
    admin.dispose()

    config = Config(Path(__file__).parents[1] / "alembic.ini")
    config.attributes["database_url"] = test_url
    command.upgrade(config, "head")

    engine = create_engine(test_url)
    yield engine
    engine.dispose()


@pytest.fixture
def db(test_engine):
    """A session whose changes are all undone after the test."""
    with test_engine.connect() as connection:
        transaction = connection.begin()
        # Savepoints let a test call commit() or rollback() without ending the outer transaction.
        with Session(connection, join_transaction_mode="create_savepoint") as session:
            yield session
        transaction.rollback()
