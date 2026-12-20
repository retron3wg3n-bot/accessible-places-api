"""Tests for accounts."""

import jwt
import pytest
from pydantic import ValidationError
from sqlalchemy import func, select

from app import auth
from app.config import Settings, settings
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


def login(client, email="ann@example.com", password=PASSWORD):
    return client.post("/auth/login", json={"email": email, "password": password})


@pytest.mark.parametrize("email", ["ann@example.com", "ANN@Example.com"])
def test_login_returns_a_token_for_the_user(client, email):
    user_id = register(client).json()["id"]

    response = login(client, email)

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert (body["token_type"], body["expires_in"]) == ("bearer", 1800)
    claims = jwt.decode(
        body["access_token"], settings.jwt_secret.get_secret_value(), algorithms=["HS256"]
    )
    # Exactly these, because anyone can read what's inside a token.
    assert claims.keys() == {"sub", "iat", "exp"}
    assert claims["sub"] == str(user_id)
    assert claims["exp"] - claims["iat"] == 1800


def test_wrong_password_and_unknown_email_look_the_same(client):
    register(client)

    wrong = login(client, password="not the password")
    unknown = login(client, email="nobody@example.com")

    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json() == {"detail": "Incorrect email or password"}
    assert wrong.headers["www-authenticate"] == unknown.headers["www-authenticate"] == "Bearer"


def test_unknown_email_still_checks_a_hash(client, monkeypatch):
    checked = []
    monkeypatch.setattr(auth, "verify_password", lambda *args: checked.append(args) or True)

    # Even if the dummy hash somehow matched, there's no account to log in to.
    assert login(client, email="nobody@example.com").status_code == 401
    assert len(checked) == 1


@pytest.mark.parametrize("key", [None, "", "too-short"])
def test_app_needs_a_strong_signing_key(monkeypatch, key):
    monkeypatch.delenv("JWT_SECRET")
    if key is not None:
        monkeypatch.setenv("JWT_SECRET", key)

    with pytest.raises(ValidationError, match="jwt_secret"):
        Settings(_env_file=None)
