"""Tests for accounts."""

import pytest
from sqlalchemy import func, select

from app.models import User
from app.security import hash_password, verify_password

# Made up, for tests only.
PASSWORD = "correct horse battery"


def register(client, email="ann@example.com", password=PASSWORD, **extra):
    return client.post("/auth/register", json={"email": email, "password": password} | extra)


def count_users(db):
    return db.scalar(select(func.count()).select_from(User))


def test_register(client, db):
    response = register(client)

    assert response.status_code == 201
    user = db.scalar(select(User))
    # Exactly these fields, so the hash can't be returned by accident.
    assert response.json().keys() == {"id", "email", "created_at"}
    assert response.json()["email"] == user.email == "ann@example.com"


def test_password_is_stored_as_an_argon2_hash(client, db):
    register(client)

    stored = db.scalar(select(User.password_hash))
    assert stored.startswith("$argon2id$")
    assert verify_password(PASSWORD, stored)
    assert not verify_password(PASSWORD + "x", stored)


def test_same_password_gets_different_hashes():
    assert hash_password(PASSWORD) != hash_password(PASSWORD)


@pytest.mark.parametrize("email", ["ann@example.com", "ANN@Example.com"])
def test_register_rejects_an_email_already_in_use(client, db, email):
    register(client)

    response = register(client, email)

    assert response.status_code == 409
    assert response.json() == {"detail": "Email already registered"}
    assert count_users(db) == 1


@pytest.mark.parametrize(
    "email", [None, "", "ann", "ann@", "a b@example.com", "a" * 250 + "@x.com"]
)
def test_register_rejects_invalid_emails(client, db, email):
    assert register(client, email).status_code == 422
    assert count_users(db) == 0


@pytest.mark.parametrize("length, status", [(11, 422), (12, 201), (128, 201), (129, 422)])
def test_password_length(client, length, status):
    response = register(client, password="é" * length)

    assert response.status_code == status
    assert "éé" not in response.text


def test_password_is_not_trimmed(client, db):
    register(client, password=f" {PASSWORD} ")

    assert verify_password(f" {PASSWORD} ", db.scalar(select(User.password_hash)))


def test_register_rejects_unknown_fields(client, db):
    assert register(client, is_admin=True).status_code == 422
    assert count_users(db) == 0
