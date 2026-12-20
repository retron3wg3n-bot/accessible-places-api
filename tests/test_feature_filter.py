"""Tests for listing only the places that have a feature."""

import pytest

from app.models import Feature, Place, Report, User

# The reports on each place's ramp, and whether ?feature=test_ramp should list it.
CASES = {
    "only yes": (["yes"], True),
    "more yes": (["yes", "yes", "yes", "broken"], True),
    "more yes than both together": (["yes", "yes", "yes", "no", "broken"], True),
    "tie with broken": (["yes", "yes", "broken", "broken"], False),
    "tie with both together": (["yes", "yes", "no", "broken"], False),
    "only no": (["no"], False),
    "only broken": (["broken"], False),
    "no reports": ([], False),
}
LISTED = [name for name, (_, listed) in CASES.items() if listed]


@pytest.fixture
def places(db):
    """One place for each case. The first is in another city."""
    ramp = Feature(code="test_ramp", label="Ramp")
    lift = Feature(code="test_lift", label="Lift")
    unused = Feature(code="test_loop", label="Loop")
    users = [User(email=f"user{n}@example.com", password_hash="x") for n in range(5)]
    db.add_all([ramp, lift, unused, *users])
    for number, (name, (statuses, listed)) in enumerate(CASES.items()):
        place = Place(
            name=name,
            address="1 Example Street",
            city="Sampleville" if number else "Exampleton",
            category="library",
        )
        db.add(place)
        db.flush()
        reports = [(user, ramp, status) for user, status in zip(users, statuses, strict=False)]
        # The lift is the opposite of the ramp, so mixing the two up gives the wrong places.
        reports += [(user, lift, "no" if listed else "yes") for user in users]
        db.add_all(
            Report(user_id=user.id, place_id=place.id, feature_id=feature.id, status=status)
            for user, feature, status in reports
        )
    db.commit()


def names(response):
    assert response.status_code == 200
    return [place["name"] for place in response.json()["places"]]


def test_only_places_with_mostly_yes_reports(client, places):
    assert names(client.get("/places?feature=test_ramp")) == LISTED
    assert names(client.get("/places?feature=test_lift")) == [n for n in CASES if n not in LISTED]


def test_feature_nobody_has_reported(client, places):
    assert names(client.get("/places?feature=test_loop")) == []


def test_together_with_another_filter(client, places):
    assert names(client.get("/places?feature=test_ramp&city=sampleville")) == LISTED[1:]


def test_together_with_paging(client, places):
    first = client.get("/places?feature=test_ramp&limit=2")
    after = first.json()["next_after"]
    second = client.get(f"/places?feature=test_ramp&limit=2&after={after}")

    assert names(first) == LISTED[:2]
    assert names(second) == LISTED[2:]
    assert second.json()["next_after"] is None


# An empty list would wrongly suggest that no place has the feature.
@pytest.mark.parametrize("code", ["test_pool", "", "%00", "Test_Ramp", "a" * 51])
def test_unknown_feature_is_an_error(client, places, code):
    response = client.get(f"/places?feature={code}")

    assert response.status_code == 422
    # The same shape as every other 422, so callers only need to handle one.
    assert response.json()["detail"][0]["loc"] == ["query", "feature"]
