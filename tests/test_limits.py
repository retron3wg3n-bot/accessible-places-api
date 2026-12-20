"""Tests for the limits on logging in and registering."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text

from app import auth
from app.limits import client_network
from app.main import app
from app.models import RateLimit, User
from app.security import hash_password

PASSWORD = "correct horse battery"


@pytest.fixture
def ann(db):
    db.add(User(email="ann@example.com", password_hash=hash_password(PASSWORD)))
    db.commit()


def from_ip(address):
    return TestClient(app, client=(address, 50000))


def login(client, email="ann@example.com", password="wrong"):
    return client.post("/auth/login", json={"email": email, "password": password})


def register(client, email):
    return client.post("/auth/register", json={"email": email, "password": PASSWORD})


def let_limits_expire(db):
    db.execute(text("UPDATE rate_limits SET expires_at = now() - interval '1 second'"))
    db.commit()


def test_logins_from_one_address_are_limited(client, db, ann):
    # Different emails, so that only the limit on the address counts.
    codes = [login(from_ip("192.0.2.1"), f"user{n}@example.com").status_code for n in range(11)]
    assert codes == [401] * 10 + [429]

    # Even the right password doesn't help, but other addresses aren't affected.
    blocked = login(from_ip("192.0.2.1"), password=PASSWORD)
    assert blocked.status_code == 429
    assert blocked.json() == {"detail": "Too many attempts. Try again later."}
    assert 1 <= int(blocked.headers["retry-after"]) <= 60
    assert login(from_ip("192.0.2.2"), password=PASSWORD).status_code == 200

    let_limits_expire(db)
    assert login(from_ip("192.0.2.1"), password=PASSWORD).status_code == 200


# The same for an email with no account, or the limit would show which emails have one.
@pytest.mark.parametrize("email", ["ann@example.com", "nobody@example.com"])
def test_failed_logins_for_one_email_are_limited(client, db, ann, email):
    codes = [login(from_ip(f"192.0.2.{n}"), email).status_code for n in range(11)]
    assert codes == [401] * 10 + [429]

    blocked = login(from_ip("192.0.2.99"), email.upper(), PASSWORD)
    assert blocked.status_code == 429
    assert 60 < int(blocked.headers["retry-after"]) <= 900
    assert login(from_ip("192.0.2.99"), "someone-else@example.com").status_code == 401


def test_successful_logins_do_not_use_up_the_email_limit(client, ann):
    for n in range(12):
        assert login(from_ip(f"192.0.2.{n}"), password=PASSWORD).status_code == 200


def test_a_successful_login_does_not_reset_the_failures(client, ann):
    # Otherwise someone guessing would get 10 more tries whenever the real user logged in.
    for n in range(9):
        login(from_ip(f"192.0.2.{n}"))
    assert login(from_ip("192.0.2.50"), password=PASSWORD).status_code == 200

    assert login(from_ip("192.0.2.51")).status_code == 401
    assert login(from_ip("192.0.2.52")).status_code == 429


def test_registering_is_limited(client, db):
    codes = [register(from_ip("192.0.2.1"), f"u{n}@example.com").status_code for n in range(6)]

    assert codes == [201] * 5 + [429]
    assert db.scalar(select(func.count()).select_from(User)) == 5
    assert register(from_ip("192.0.2.2"), "other@example.com").status_code == 201


def test_passwords_are_not_hashed_once_limited(client, monkeypatch):
    # Hashing is what uses up the server, so a limit that came after it would be useless.
    hashed = []
    monkeypatch.setattr(auth, "verify_password", lambda *args: hashed.append(args) and False)
    monkeypatch.setattr(auth, "hash_password", lambda *args: hashed.append(args) or "x")

    for n in range(15):
        login(client, f"user{n}@example.com")
        register(client, f"user{n}@example.com")

    assert len(hashed) == 10 + 5


def test_a_forged_address_header_is_ignored(client):
    codes = [
        client.post(
            "/auth/login",
            json={"email": f"user{n}@example.com", "password": "wrong"},
            headers={"X-Forwarded-For": f"192.0.2.{n}"},
        ).status_code
        for n in range(11)
    ]

    assert codes[-1] == 429


def test_emails_and_addresses_are_not_stored_as_they_are(client, db):
    login(from_ip("192.0.2.1"))

    keys = db.scalars(select(RateLimit.key)).all()
    assert len(keys) == 2
    assert not any("ann" in key or "192.0.2" in key for key in keys)


def test_expired_rows_are_deleted(client, db):
    login(from_ip("192.0.2.1"), "old@example.com")
    let_limits_expire(db)

    login(from_ip("192.0.2.2"), "new@example.com")

    assert db.scalar(select(func.count()).select_from(RateLimit)) == 2


@pytest.mark.parametrize(
    "address, network",
    [
        ("192.0.2.1", "192.0.2.1"),
        # One home or server usually gets a whole /64, so count all of it as one.
        ("2001:db8:1:2:3:4:5:6", "2001:db8:1:2::"),
        # An IPv4 address written as IPv6. These must not all be counted together.
        ("::ffff:192.0.2.1", "192.0.2.1"),
        ("testclient", "testclient"),
    ],
)
def test_client_network(address, network):
    assert client_network(address) == network
