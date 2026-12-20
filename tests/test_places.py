"""Tests for /places."""

import pytest
from sqlalchemy import func, select

from app.models import Place


@pytest.fixture
def place(db):
    place = Place(
        name="Sample Library", address="1 Example Street", city="Sampleville", category="library"
    )
    db.add(place)
    db.commit()
    return place


def test_get_place(client, place):
    response = client.get(f"/places/{place.id}")

    assert response.status_code == 200
    body = response.json()
    assert body.pop("created_at")
    # Exactly these fields, so a private one can't be added by accident.
    assert body == {
        "id": place.id,
        "name": "Sample Library",
        "address": "1 Example Street",
        "city": "Sampleville",
        "category": "library",
    }


def test_get_missing_place(client, place):
    response = client.get(f"/places/{place.id + 1}")

    assert response.status_code == 404
    # FastAPI's own 404, for an address that doesn't exist, says "Not Found" instead.
    assert response.json() == {"detail": "Place not found"}


# The last one is too big for the id column, so the database would raise an error.
@pytest.mark.parametrize("place_id", ["abc", "0", "-1", "2147483648"])
def test_get_place_rejects_invalid_ids(client, place_id):
    assert client.get(f"/places/{place_id}").status_code == 422


NEW_PLACE = {
    "name": "Sample Museum",
    "address": "2 Example Street",
    "city": "Sampleville",
    "category": "museum",
}


def count_places(db):
    return db.scalar(select(func.count()).select_from(Place))


def test_create_place(client):
    response = client.post("/places", json=NEW_PLACE)

    assert response.status_code == 201
    body = response.json()
    assert body.items() >= NEW_PLACE.items()
    # The Location header says where to find the new place.
    assert response.headers["location"] == f"/places/{body['id']}"
    assert client.get(response.headers["location"]).json() == body


def test_create_place_trims_spaces(client):
    response = client.post("/places", json=NEW_PLACE | {"name": "  Sample Museum  "})

    assert response.json()["name"] == "Sample Museum"


@pytest.mark.parametrize("field", list(NEW_PLACE))
@pytest.mark.parametrize("value", [None, "", "   ", 5, "a\x00b", "a\nb"])
def test_create_place_rejects_bad_values(client, db, field, value):
    response = client.post("/places", json=NEW_PLACE | {field: value})

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", field]
    assert count_places(db) == 0


@pytest.mark.parametrize("field", list(NEW_PLACE))
def test_create_place_requires_every_field(client, field):
    body = {key: value for key, value in NEW_PLACE.items() if key != field}

    assert client.post("/places", json=body).status_code == 422


@pytest.mark.parametrize("field", list(NEW_PLACE))
def test_create_place_length_limits_match_the_columns(client, field):
    limit = Place.__table__.c[field].type.length

    assert client.post("/places", json=NEW_PLACE | {field: "é" * limit}).status_code == 201
    assert client.post("/places", json=NEW_PLACE | {field: "é" * (limit + 1)}).status_code == 422


@pytest.mark.parametrize("extra", [{"id": 1}, {"created_by": 1}, {"nmae": "typo"}])
def test_create_place_rejects_unknown_fields(client, db, extra):
    assert client.post("/places", json=NEW_PLACE | extra).status_code == 422
    assert count_places(db) == 0


@pytest.mark.parametrize("field", list(NEW_PLACE))
def test_update_place_changes_only_what_was_sent(client, place, field):
    before = client.get(f"/places/{place.id}").json()

    response = client.patch(f"/places/{place.id}", json={field: "  Changed  "})

    assert response.status_code == 200
    assert response.json() == before | {field: "Changed"}
    # It was saved, not just returned.
    assert client.get(f"/places/{place.id}").json() == before | {field: "Changed"}


def test_update_place_with_nothing_to_change(client, place):
    before = client.get(f"/places/{place.id}").json()

    response = client.patch(f"/places/{place.id}", json={})

    assert response.status_code == 200
    assert response.json() == before


# Leaving a field out keeps it. Sending null would remove it, and every field is required.
@pytest.mark.parametrize("change", [{"name": None}, {"name": " "}, {"id": 5}, {"created_by": 1}])
def test_update_place_rejects_bad_changes(client, place, change):
    before = client.get(f"/places/{place.id}").json()

    response = client.patch(f"/places/{place.id}", json={"city": "Elsewhere"} | change)

    assert response.status_code == 422
    # The valid part of the request wasn't saved either.
    assert client.get(f"/places/{place.id}").json() == before


def test_update_missing_place(client, place):
    response = client.patch(f"/places/{place.id + 1}", json={"name": "New Name"})

    assert response.status_code == 404
    assert response.json() == {"detail": "Place not found"}


def test_update_place_leaves_other_places_alone(client, place):
    other = client.post("/places", json=NEW_PLACE).json()

    client.patch(f"/places/{place.id}", json={"name": "New Name"})

    assert client.get(f"/places/{other['id']}").json() == other
