"""Tests for the summary of reports shown with each place."""

from datetime import UTC, datetime

import pytest

from app.models import Feature, Place, Report, User

JAN, FEB, MAR = (datetime(2026, month, 1, tzinfo=UTC) for month in (1, 2, 3))


@pytest.fixture
def data(db, user):
    """Two places, two features and three users, but no reports yet."""
    places = [
        Place(name=name, address="1 Example Street", city="Sampleville", category="library")
        for name in ("Sample Library", "Other Library")
    ]
    places[0].created_by = user.id
    features = [Feature(code="test_ramp", label="Ramp"), Feature(code="test_lift", label="Lift")]
    users = [user] + [User(email=f"{n}@example.com", password_hash="x") for n in ("bo", "cy")]
    for rows in (places, features, users):
        for row in rows:  # One at a time, so that the IDs are in a known order.
            db.add(row)
            db.flush()
    db.commit()
    return places, features, users


def add_report(db, user, place, feature, status, updated_at):
    db.add(
        Report(
            user_id=user.id,
            place_id=place.id,
            feature_id=feature.id,
            status=status,
            note="A private-looking note",
            updated_at=updated_at,
        )
    )
    db.commit()


def empty(code, label):
    return {"code": code, "label": label, "yes": 0, "no": 0, "broken": 0, "last_reported_at": None}


def test_every_feature_is_listed_without_reports(client, data):
    places, _, _ = data

    features = client.get(f"/places/{places[0].id}").json()["features"]

    assert features == [empty("test_ramp", "Ramp"), empty("test_lift", "Lift")]


def test_reports_are_counted_by_status(client, data, db):
    places, (ramp, lift), users = data
    # The newest report is in the middle, so neither the first nor the last is right by luck.
    add_report(db, users[0], places[0], ramp, "yes", JAN)
    add_report(db, users[1], places[0], ramp, "yes", MAR)
    add_report(db, users[2], places[0], ramp, "broken", FEB)
    add_report(db, users[0], places[0], lift, "no", JAN)

    features = client.get(f"/places/{places[0].id}").json()["features"]

    # Exactly these fields, so notes and users aren't shown.
    last = [feature.pop("last_reported_at") for feature in features]
    assert features == [
        {"code": "test_ramp", "label": "Ramp", "yes": 2, "no": 0, "broken": 1},
        {"code": "test_lift", "label": "Lift", "yes": 0, "no": 1, "broken": 0},
    ]
    assert [datetime.fromisoformat(time) for time in last] == [MAR, JAN]


def test_reports_on_other_places_are_not_counted(client, data, db):
    places, (ramp, _), users = data
    add_report(db, users[0], places[1], ramp, "yes", JAN)

    # Both features are still listed, although one only has reports somewhere else.
    features = client.get(f"/places/{places[0].id}").json()["features"]

    assert features == [empty("test_ramp", "Ramp"), empty("test_lift", "Lift")]


def test_changing_a_report_moves_the_count(user_client, data):
    places, _, _ = data
    url = f"/places/{places[0].id}"

    for status in ("yes", "broken"):
        user_client.put(f"{url}/reports/test_ramp", json={"status": status})

    ramp = user_client.get(url).json()["features"][0]
    assert (ramp["yes"], ramp["no"], ramp["broken"]) == (0, 0, 1)


def test_changing_a_place_returns_the_summary_too(user_client, data, db):
    places, (ramp, _), users = data
    add_report(db, users[1], places[0], ramp, "yes", JAN)
    url = f"/places/{places[0].id}"

    response = user_client.patch(url, json={"name": "New Name"})

    assert response.json()["features"][0]["yes"] == 1
    assert response.json() == user_client.get(url).json()
