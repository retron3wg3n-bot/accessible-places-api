"""Tests for sending accessibility reports."""

from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.main import app
from app.models import Feature, Place, Report, User
from app.security import create_access_token


@pytest.fixture
def place(db):
    # Nobody owns it, which must not stop anyone from reporting on it.
    place = Place(
        name="Sample Library", address="1 Example Street", city="Sampleville", category="library"
    )
    db.add(place)
    db.commit()
    return place


@pytest.fixture
def features(db):
    features = [Feature(code="test_ramp", label="Ramp"), Feature(code="test_lift", label="Lift")]
    db.add_all(features)
    db.commit()
    return features


@pytest.fixture
def url(place, features):
    return f"/places/{place.id}/reports/test_ramp"


def count_reports(db):
    return db.scalar(select(func.count()).select_from(Report))


def test_send_a_report(user_client, user, place, features, url, db):
    response = user_client.put(url, json={"status": "broken", "note": "  Blocked by a bin  "})

    assert response.status_code == 200
    body = response.json()
    # Exactly these fields, so that nobody can see who sent a report.
    assert body.keys() == {"feature", "status", "note", "updated_at"}
    assert (body["feature"], body["status"]) == ("test_ramp", "broken")
    assert body["note"] == "Blocked by a bin"
    report = db.scalars(select(Report)).one()
    assert (report.user_id, report.place_id, report.feature_id) == (
        user.id,
        place.id,
        features[0].id,
    )
    assert (report.status, report.note) == ("broken", "Blocked by a bin")


def test_sending_again_replaces_the_report(user_client, user, place, features, url, db):
    old = datetime(2020, 1, 1, tzinfo=UTC)
    report = Report(
        user_id=user.id,
        place_id=place.id,
        feature_id=features[0].id,
        status="broken",
        note="Blocked",
        updated_at=old,
    )
    db.add(report)
    db.commit()

    response = user_client.put(url, json={"status": "yes"})

    assert response.status_code == 200
    assert count_reports(db) == 1
    db.refresh(report)
    # PUT replaces the whole report, so the old note goes too.
    assert (report.status, report.note) == ("yes", None)
    assert report.updated_at > old
    assert datetime.fromisoformat(response.json()["updated_at"]) == report.updated_at


def test_reports_are_separate_for_each_user_and_feature(user_client, place, url, db):
    other = User(email="bo@example.com", password_hash="not-a-real-hash")
    db.add(other)
    db.commit()
    token = create_access_token(other.id)
    other_client = TestClient(app, headers={"Authorization": f"Bearer {token}"})

    user_client.put(url, json={"status": "yes"})
    other_client.put(url, json={"status": "no"})
    user_client.put(f"/places/{place.id}/reports/test_lift", json={"status": "broken"})

    assert sorted(db.scalars(select(Report.status))) == ["broken", "no", "yes"]


def test_report_needs_a_login(client, url, db):
    assert client.put(url, json={"status": "yes"}).status_code == 401
    assert count_reports(db) == 0


def test_report_on_a_missing_place(user_client, place, features):
    url = f"/places/{place.id + 1}/reports/test_ramp"
    response = user_client.put(url, json={"status": "yes"})

    assert response.status_code == 404
    assert response.json() == {"detail": "Place not found"}


def test_report_on_an_unknown_feature(user_client, place, features):
    response = user_client.put(f"/places/{place.id}/reports/test_pool", json={"status": "yes"})

    assert response.status_code == 404
    assert response.json() == {"detail": "Feature not found"}


# %00 is the null character, which PostgreSQL can't accept. %FF isn't valid text.
@pytest.mark.parametrize("code", ["%00", "%FF", "a%0A", "a" * 51])
def test_malformed_feature_code(user_client, place, code):
    response = user_client.put(f"/places/{place.id}/reports/{code}", json={"status": "yes"})

    assert response.status_code == 422


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"status": None},
        {"status": "maybe"},
        {"status": "YES"},
        {"status": "yes", "note": "  "},
        {"status": "yes", "note": "a\x00b"},
        {"status": "yes", "user_id": 1},
    ],
)
def test_invalid_reports(user_client, url, db, body):
    assert user_client.put(url, json=body).status_code == 422
    assert count_reports(db) == 0


# Saving each one also checks that the database allows every status the API does.
@pytest.mark.parametrize("status", ["yes", "no", "broken"])
def test_every_status_is_accepted(user_client, url, status):
    assert user_client.put(url, json={"status": status}).json()["status"] == status


def test_note_length_limit_matches_the_column(user_client, url):
    limit = Report.__table__.c.note.type.length

    for length, expected in ((limit, 200), (limit + 1, 422)):
        response = user_client.put(url, json={"status": "yes", "note": "é" * length})
        assert response.status_code == expected
