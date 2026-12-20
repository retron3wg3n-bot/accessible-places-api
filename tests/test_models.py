"""Tests for the rules the database enforces."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.models import Feature, Place, Report, User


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


@pytest.fixture
def parts(db):
    """A saved user, place and feature to report on."""
    user, place = make_user(), make_place()
    feature = Feature(code="step_free_entrance", label="Step-free entrance")
    db.add_all([user, place, feature])
    db.commit()
    return user, place, feature


def make_report(parts, **changes):
    user, place, feature = parts
    values = {
        "user_id": user.id,
        "place_id": place.id,
        "feature_id": feature.id,
        "status": "yes",
    }
    return Report(**(values | changes))


def test_feature_code_is_unique(db, parts):
    db.add(Feature(code="step_free_entrance", label="Another label"))
    with pytest.raises(IntegrityError, match="uq_features_code"):
        db.commit()


@pytest.mark.parametrize("status", ["yes", "no", "broken"])
def test_report_accepts_each_status(db, parts, status):
    db.add(make_report(parts, status=status))
    db.commit()


@pytest.mark.parametrize("status", ["maybe", "YES", ""])
def test_report_rejects_other_statuses(db, parts, status):
    db.add(make_report(parts, status=status))
    with pytest.raises(IntegrityError, match="ck_reports_status_valid"):
        db.commit()


def test_one_report_per_user_place_and_feature(db, parts):
    db.add(make_report(parts))
    db.commit()

    db.add(make_report(parts, status="no"))
    with pytest.raises(IntegrityError, match="uq_reports_place_feature_user"):
        db.commit()


def test_different_users_can_report_the_same_thing(db, parts):
    other = make_user("bo@example.com")
    db.add(other)
    db.flush()
    db.add_all([make_report(parts), make_report(parts, user_id=other.id, status="no")])
    db.commit()

    assert db.scalar(select(func.count()).select_from(Report)) == 2


def test_editing_a_report_updates_its_time(db, parts):
    # Start with an old time. now() is fixed within a transaction, and each test is one transaction.
    old = datetime(2020, 1, 1, tzinfo=UTC)
    report = make_report(parts, updated_at=old)
    db.add(report)
    db.commit()

    report.status = "broken"
    db.commit()

    assert report.updated_at > old


@pytest.mark.parametrize("deleted", [0, 1], ids=["user", "place"])
def test_reports_are_deleted_with_their_user_or_place(db, parts, deleted):
    db.add(make_report(parts))
    db.commit()

    db.delete(parts[deleted])
    db.commit()

    assert db.scalar(select(func.count()).select_from(Report)) == 0


def test_feature_in_use_cannot_be_deleted(db, parts):
    db.add(make_report(parts))
    db.commit()

    db.delete(parts[2])
    with pytest.raises(IntegrityError, match="fk_reports_feature_id"):
        db.commit()
