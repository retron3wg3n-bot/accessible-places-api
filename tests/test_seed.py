"""Tests for the starting data."""

from sqlalchemy import func, select

from app.models import Feature, Place
from app.seed import FEATURES, SAMPLE_PLACES, seed_features, seed_sample_places


def count(db, model):
    return db.scalar(select(func.count()).select_from(model))


def test_seeding_twice_adds_everything_once(db):
    for _ in range(2):
        seed_features(db)
        seed_sample_places(db)
        db.commit()

    assert count(db, Feature) == len(FEATURES)
    assert count(db, Place) == len(SAMPLE_PLACES)


def test_seeding_updates_a_label_but_keeps_the_feature(db):
    feature = Feature(code="elevator", label="Old label")
    db.add(feature)
    db.commit()
    original_id = feature.id

    seed_features(db)
    db.commit()

    assert (feature.id, feature.label) == (original_id, FEATURES["elevator"])


def test_seeding_leaves_other_places_alone(db):
    # It shares a sample's name, but is somewhere else.
    db.add(Place(name="Sample Cafe", address="9 Other Road", city="Elsewhere", category="cafe"))
    db.commit()

    seed_sample_places(db)
    db.commit()

    assert count(db, Place) == len(SAMPLE_PLACES) + 1
