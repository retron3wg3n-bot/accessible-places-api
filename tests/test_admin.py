"""Tests for deleting places and for admins."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.admin import set_admin
from app.main import app
from app.models import Feature, Place, Report, User
from app.security import create_access_token


def log_in_as(user):
    return TestClient(app, headers={"Authorization": f"Bearer {create_access_token(user.id)}"})


def add_user(db, email, is_admin=False):
    user = User(email=email, password_hash="not-a-real-hash", is_admin=is_admin)
    db.add(user)
    db.commit()
    return user


def add_place(db, owner=None):
    place = Place(
        name="Sample Cafe",
        address="3 Example Street",
        city="Sampleville",
        category="cafe",
        created_by=owner.id if owner else None,
    )
    db.add(place)
    db.commit()
    return place


def count(db, model):
    return db.scalar(select(func.count()).select_from(model))


@pytest.fixture
def admin_client(client, db):
    return log_in_as(add_user(db, "admin@example.com", is_admin=True))


def test_new_accounts_are_not_admins(client, db):
    body = {"email": "ann@example.com", "password": "correct horse battery"}

    assert client.post("/auth/register", json=body).status_code == 201
    assert db.scalars(select(User.is_admin)).all() == [False]


def test_owner_can_delete_their_place_and_its_reports(user_client, user, db):
    place, other = add_place(db, user), add_place(db, user)
    feature = Feature(code="test_ramp", label="Ramp")
    db.add(feature)
    db.flush()
    for row in (place, other):
        db.add(Report(user_id=user.id, place_id=row.id, feature_id=feature.id, status="yes"))
    db.commit()
    place_id, other_id = place.id, other.id

    response = user_client.delete(f"/places/{place_id}")

    assert response.status_code == 204
    assert response.content == b""
    assert user_client.get(f"/places/{place_id}").status_code == 404
    assert user_client.delete(f"/places/{place_id}").status_code == 404
    # Nothing else was deleted.
    db.expire_all()
    assert db.scalars(select(Place.id)).all() == [other_id]
    assert db.scalars(select(Report.place_id)).all() == [other_id]
    assert count(db, User) == count(db, Feature) == 1


@pytest.mark.parametrize("has_owner", [True, False], ids=["another user's", "nobody's"])
def test_others_cannot_delete_a_place(user_client, db, has_owner):
    place = add_place(db, add_user(db, "bo@example.com") if has_owner else None)

    response = user_client.delete(f"/places/{place.id}")

    assert response.status_code == 403
    assert response.json() == {"detail": "Only the person who added a place can delete it"}
    assert count(db, Place) == 1


def test_deleting_needs_a_login(client, db):
    place = add_place(db)

    assert client.delete(f"/places/{place.id}").status_code == 401
    assert count(db, Place) == 1


@pytest.mark.parametrize("has_owner", [True, False], ids=["another user's", "nobody's"])
def test_admins_can_change_and_delete_any_place(admin_client, db, has_owner):
    owner = add_user(db, "bo@example.com") if has_owner else None
    place = add_place(db, owner)
    url = f"/places/{place.id}"

    assert admin_client.patch(url, json={"name": "Fixed"}).json()["name"] == "Fixed"
    # Changing a place doesn't make it the admin's.
    db.refresh(place)
    assert place.created_by == (owner.id if owner else None)
    assert admin_client.delete(url).status_code == 204
    assert count(db, Place) == 0


def test_admin_command(client, db):
    user = add_user(db, "Ann@example.com")
    place = add_place(db)
    ann = log_in_as(user)

    assert set_admin(db, "ann@EXAMPLE.com", True)
    assert ann.patch(f"/places/{place.id}", json={"name": "Fixed"}).status_code == 200

    # It stops at once, although the login token is still valid.
    assert set_admin(db, "ann@example.com", False)
    assert ann.delete(f"/places/{place.id}").status_code == 403


def test_admin_command_with_an_unknown_email(db):
    add_user(db, "ann@example.com")

    assert not set_admin(db, "nobody@example.com", True)
    assert db.scalars(select(User.is_admin)).all() == [False]


def test_the_api_cannot_make_admins(client):
    # Every request body in the API's own description, checked for anything about admins.
    schemas = client.get("/openapi.json").json()["components"]["schemas"]

    assert not [
        name for name, schema in schemas.items() if "admin" in str(schema.get("properties"))
    ]
