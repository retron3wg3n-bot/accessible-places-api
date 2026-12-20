"""Tests for /places."""

import pytest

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
