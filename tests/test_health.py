"""Tests for /, /live and /health. The first needs PostgreSQL running: docker compose up -d db"""

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db import get_db
from app.main import app


def test_health_ok():
    response = TestClient(app).get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_reports_unreachable_database():
    # Nothing listens on port 1, so connecting fails straight away.
    broken = create_engine("postgresql+psycopg://user:secret@127.0.0.1:1/none")

    def broken_db():
        with Session(broken) as session:
            yield session

    app.dependency_overrides[get_db] = broken_db
    try:
        response = TestClient(app).get("/health")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 503
    assert response.json() == {"detail": "Database unavailable"}


def test_live_does_not_use_the_database():
    def no_db():
        raise AssertionError("/live used the database")

    app.dependency_overrides[get_db] = no_db
    try:
        response = TestClient(app).get("/live")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200


def test_home_page_leads_to_the_documentation():
    client = TestClient(app)

    response = client.get("/", follow_redirects=False)

    assert response.status_code == 307
    assert response.headers["location"] == "/docs"
    assert client.get("/").status_code == 200
