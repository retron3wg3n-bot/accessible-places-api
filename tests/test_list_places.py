"""Tests for listing places."""

import pytest

from app.models import Place


@pytest.fixture
def places(db):
    """Five places, returned as a dict of name to ID, in the order they were added."""
    rows = [
        ("A", "Sampleville", "library"),
        ("B", "Sampleville", "museum"),
        ("C", "Exampleton", "library"),
        ("D", "SAMPLEVILLE", "Library"),
        ("E", "Sampleville Heights", "park"),
    ]
    ids = {}
    for name, city, category in rows:
        place = Place(name=name, address="1 Example Street", city=city, category=category)
        db.add(place)
        db.flush()  # One at a time, so that the IDs are in a known order.
        ids[name] = place.id
    db.commit()
    return ids


def names(response):
    assert response.status_code == 200
    return "".join(place["name"] for place in response.json()["places"])


def test_list_places(client, places):
    response = client.get("/places")

    assert names(response) == "ABCDE"
    assert response.json()["next_after"] is None
    first = response.json()["places"][0]
    assert first.pop("created_at")
    # Exactly these fields, so a private one can't be added by accident.
    assert first == {
        "id": places["A"],
        "name": "A",
        "address": "1 Example Street",
        "city": "Sampleville",
        "category": "library",
    }


def test_no_places(client):
    assert client.get("/places").json() == {"places": [], "next_after": None}


@pytest.mark.parametrize(
    "filters, expected",
    [
        # Upper and lower case don't matter, but part of a name isn't enough.
        ({"city": "sampleville"}, "ABD"),
        ({"city": " Sampleville "}, "ABD"),
        ({"city": "Sample"}, ""),
        ({"city": "Sample%"}, ""),
        ({"category": "LIBRARY"}, "ACD"),
        ({"city": "Sampleville", "category": "library"}, "AD"),
        ({"city": "Nowhere"}, ""),
    ],
)
def test_filters(client, places, filters, expected):
    assert names(client.get("/places", params=filters)) == expected


@pytest.mark.parametrize(
    "filters, limit, pages",
    [
        ({}, 2, ["AB", "CD", "E"]),
        # When the last page is exactly full, there mustn't be an empty one after it.
        ({}, 5, ["ABCDE"]),
        ({}, 1, ["A", "B", "C", "D", "E"]),
        ({"city": "Sampleville"}, 2, ["AB", "D"]),
    ],
)
def test_following_next_after_visits_every_place_once(client, places, filters, limit, pages):
    seen, after = [], 0
    while after is not None and len(seen) < 10:
        response = client.get("/places", params=filters | {"limit": limit, "after": after})
        seen.append(names(response))
        after = response.json()["next_after"]

    assert seen == pages


def test_deleting_a_place_between_pages_skips_nothing(client, places, db):
    after = client.get("/places", params={"limit": 2}).json()["next_after"]
    db.delete(db.get(Place, places["A"]))
    db.delete(db.get(Place, places["B"]))
    db.commit()

    assert names(client.get("/places", params={"after": after})) == "CDE"


def test_default_page_size(client, db):
    db.add_all(
        Place(name="x", address="1 Example Street", city="Sampleville", category="library")
        for _ in range(21)
    )
    db.commit()

    body = client.get("/places").json()

    assert len(body["places"]) == 20
    assert body["next_after"] == body["places"][-1]["id"]


@pytest.mark.parametrize(
    "query",
    [
        "limit=0",
        "limit=101",
        "limit=abc",
        "after=-1",
        "after=2147483648",
        "city=",
        "city=%00",
        "city=" + "a" * 101,
        "category=" + "a" * 51,
        # A misspelled filter must not quietly return every place.
        "ctiy=Sampleville",
    ],
)
def test_invalid_queries(client, places, query):
    assert client.get(f"/places?{query}").status_code == 422


def test_largest_allowed_values(client, places):
    assert names(client.get("/places?limit=100&after=2147483647")) == ""
