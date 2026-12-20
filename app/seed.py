"""Fill the database with starting data. Safe to run more than once.

python -m app.seed             the features people can report on, which every database needs
python -m app.seed --samples   also some made-up places, for development and demos
"""

import argparse

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.models import Feature, Place

FEATURES = {
    "step_free_entrance": "Step-free entrance",
    "accessible_toilet": "Accessible toilet",
    "elevator": "Working elevator",
    "braille_signs": "Braille signs",
    "hearing_loop": "Hearing loop",
    "accessible_parking": "Accessible parking",
}

# Made up, and named so that nobody mistakes them for real places.
SAMPLE_PLACES = [
    ("Sample Library", "1 Example Street", "Sampleville", "library"),
    ("Sample Museum", "2 Example Street", "Sampleville", "museum"),
    ("Sample Cafe", "3 Example Street", "Sampleville", "cafe"),
    ("Demo Train Station", "1 Test Avenue", "Demo City", "station"),
    ("Demo Clinic", "2 Test Avenue", "Demo City", "clinic"),
]


def seed_features(db: Session) -> None:
    """Add missing features, and update the labels of existing ones."""
    existing = {feature.code: feature for feature in db.scalars(select(Feature))}
    for code, label in FEATURES.items():
        if code in existing:
            existing[code].label = label
        else:
            db.add(Feature(code=code, label=label))


def seed_sample_places(db: Session) -> None:
    """Add missing sample places."""
    # Places have no unique constraint, because two real ones can share a name. For this data, the
    # name, address and city together are enough to tell whether a place is already there.
    rows = db.execute(select(Place.name, Place.address, Place.city))
    existing = {tuple(row) for row in rows}
    for name, address, city, category in SAMPLE_PLACES:
        if (name, address, city) not in existing:
            db.add(Place(name=name, address=address, city=city, category=category))


def main() -> None:
    parser = argparse.ArgumentParser(description="Fill the database with starting data.")
    parser.add_argument("--samples", action="store_true", help="also add made-up places")
    args = parser.parse_args()

    # begin() commits at the end, or undoes everything if something fails.
    with SessionLocal.begin() as db:
        seed_features(db)
        if args.samples:
            seed_sample_places(db)
    print("Done.")


if __name__ == "__main__":
    main()
