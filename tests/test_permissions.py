"""Tests for who can add and change places."""

from datetime import UTC, datetime, timedelta

import jwt
import pytest
from sqlalchemy import select

from app.config import settings
from app.models import Place, User
from app.security import create_access_token

NEW_PLACE = {
    "name": "Sample Cafe",
    "address": "3 Example Street",
    "city": "Sampleville",
    "category": "cafe",
}
KEY = settings.jwt_secret.get_secret_value()


def make_token(user, key=KEY, algorithm="HS256", remove=None, **changes):
    claims = {"sub": str(user.id), "exp": datetime.now(UTC) + timedelta(minutes=5)} | changes
    claims.pop(remove, None)
    return jwt.encode(claims, key, algorithm=algorithm)


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def test_new_place_belongs_to_the_user_who_added_it(user_client, user, db):
    place_id = user_client.post("/places", json=NEW_PLACE).json()["id"]

    assert db.get(Place, place_id).created_by == user.id


def test_made_up_token_for_the_tests_is_valid(client, user):
    # Otherwise the tests below could pass for the wrong reason.
    response = client.post("/places", json=NEW_PLACE, headers=bearer(make_token(user)))

    assert response.status_code == 201


BAD_HEADERS = {
    "missing": lambda user: {},
    "not bearer": lambda user: {"Authorization": f"Basic {make_token(user)}"},
    "nonsense": lambda user: bearer("nonsense"),
    "empty": lambda user: bearer(""),
    "expired": lambda user: bearer(make_token(user, exp=datetime.now(UTC) - timedelta(seconds=1))),
    "never expires": lambda user: bearer(make_token(user, remove="exp")),
    "no user": lambda user: bearer(make_token(user, remove="sub")),
    "user is not a number": lambda user: bearer(make_token(user, sub="ann")),
    "another key": lambda user: bearer(make_token(user, key="x" * 64)),
    # Forged tokens often claim to need no signature, or a different kind.
    "unsigned": lambda user: bearer(make_token(user, key=None, algorithm="none")),
    "another algorithm": lambda user: bearer(make_token(user, algorithm="HS512")),
}


@pytest.mark.parametrize("name", list(BAD_HEADERS))
def test_changes_need_a_valid_token(client, user, db, name):
    place = Place(**NEW_PLACE, created_by=user.id)
    db.add(place)
    db.commit()
    headers = BAD_HEADERS[name](user)

    created = client.post("/places", json=NEW_PLACE, headers=headers)
    updated = client.patch(f"/places/{place.id}", json={"name": "Hacked"}, headers=headers)

    for response in (created, updated):
        assert response.status_code == 401
        assert response.json() == {"detail": "Not logged in"}
        assert response.headers["www-authenticate"] == "Bearer"
    assert db.scalars(select(Place.name)).all() == ["Sample Cafe"]


def test_token_stops_working_when_the_account_is_deleted(user_client, user, db):
    db.delete(user)
    db.commit()

    assert user_client.post("/places", json=NEW_PLACE).status_code == 401


@pytest.mark.parametrize("has_owner", [True, False], ids=["another user's", "nobody's"])
def test_only_the_owner_can_change_a_place(user_client, db, has_owner):
    owner = User(email="bo@example.com", password_hash="not-a-real-hash")
    db.add(owner)
    db.flush()
    place = Place(**NEW_PLACE, created_by=owner.id if has_owner else None)
    db.add(place)
    db.commit()

    response = user_client.patch(f"/places/{place.id}", json={"name": "Hacked"})

    assert response.status_code == 403
    assert response.json() == {"detail": "Only the person who added a place can change it"}
    db.refresh(place)
    assert place.name == "Sample Cafe"


def test_reading_a_place_needs_no_login(client, db):
    place = Place(**NEW_PLACE)
    db.add(place)
    db.commit()

    assert client.get(f"/places/{place.id}").status_code == 200


def test_owner_can_log_in_again_and_still_change_the_place(client, user, db):
    place = Place(**NEW_PLACE, created_by=user.id)
    db.add(place)
    db.commit()

    headers = bearer(create_access_token(user.id))
    response = client.patch(f"/places/{place.id}", json={"name": "New Name"}, headers=headers)

    assert response.json()["name"] == "New Name"
