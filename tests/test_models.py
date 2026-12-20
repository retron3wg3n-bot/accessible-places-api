"""Tests for the rules the database enforces."""

import pytest
from sqlalchemy.exc import IntegrityError

from app.models import Place, User


def make_user(email="ann@example.com"):
    return User(email=email, password_hash="not-a-real-hash")


def make_place(**changes):
    values = {
        "name": "Sample Library",
        "address": "1 Example Street",
        "city": "Sampleville",
        "category": "library",
    }
    return Place(**(values | changes))


def test_database_fills_in_id_and_time(db):
    user = make_user()
    db.add(user)
    db.commit()

    assert user.id is not None
    assert user.created_at.tzinfo is not None


@pytest.mark.parametrize("email", ["ann@example.com", "Ann@Example.com"])
def test_email_is_unique_whatever_the_case(db, email):
    db.add(make_user())
    db.commit()

    db.add(make_user(email))
    with pytest.raises(IntegrityError, match="uq_users_email_lower"):
        db.commit()


@pytest.mark.parametrize("column", ["name", "address", "city", "category"])
def test_place_details_are_required(db, column):
    db.add(make_place(**{column: None}))
    with pytest.raises(IntegrityError, match=column):
        db.commit()


def test_place_creator_must_exist(db):
    db.add(make_place(created_by=999_999))
    with pytest.raises(IntegrityError, match="fk_places_created_by"):
        db.commit()


def test_place_outlives_the_account_that_added_it(db):
    user = make_user()
    db.add(user)
    db.flush()
    place = make_place(created_by=user.id)
    db.add(place)
    db.commit()

    db.delete(user)
    db.commit()
    db.refresh(place)

    assert place.created_by is None
