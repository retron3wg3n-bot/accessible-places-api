"""Endpoints for places."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query, Response
from fastapi.exceptions import RequestValidationError
from sqlalchemy import ColumnElement, and_, func, select

from app.auth import CurrentUser
from app.db import DbSession
from app.models import Feature, Place, Report, User
from app.schemas import (
    MAX_ID,
    FeatureSummary,
    PlaceBasics,
    PlaceCreate,
    PlaceOut,
    PlacePage,
    PlaceQuery,
    PlaceUpdate,
)

router = APIRouter(prefix="/places", tags=["places"])

PlaceId = Annotated[int, Path(ge=1, le=MAX_ID)]


def find_place(place_id: int, db: DbSession, lock: bool | dict[str, bool] = False) -> Place:
    """The place with this ID. Replies with a 404 if there isn't one.

    With a lock, nobody can delete the place until this request has finished with it.
    """
    place = db.get(Place, place_id, with_for_update=lock or None)
    if place is None:
        raise HTTPException(status_code=404, detail="Place not found")
    return place


def summarize_features(place_id: int, db: DbSession) -> list[FeatureSummary]:
    """Count the reports on one place, for every feature."""

    def count(status: str):
        return func.count().filter(Report.status == status).label(status)

    query = (
        select(
            Feature.code,
            Feature.label,
            count("yes"),
            count("no"),
            count("broken"),
            func.max(Report.updated_at).label("last_reported_at"),
        )
        # An outer join keeps features that have no reports. The place has to be checked here and
        # not in a WHERE, which would remove those features again.
        .outerjoin(Report, and_(Report.feature_id == Feature.id, Report.place_id == place_id))
        .group_by(Feature.id)
        .order_by(Feature.id)
    )
    return [FeatureSummary.model_validate(row) for row in db.execute(query)]


def check_can_edit(place: Place, user: User, action: str) -> None:
    """Replies with a 403 unless the user added this place or is an admin."""
    # Places with no owner, such as the samples, are left to the admins.
    if place.created_by != user.id and not user.is_admin:
        raise HTTPException(
            status_code=403, detail=f"Only the person who added a place can {action} it"
        )


def describe_place(place: Place, db: DbSession) -> PlaceOut:
    basics = PlaceBasics.model_validate(place)
    return PlaceOut(**basics.model_dump(), features=summarize_features(place.id, db))


def has_feature(code: str, db: DbSession) -> ColumnElement[bool]:
    """A condition for places where "yes" reports outnumber "no" and "broken" ones combined."""
    feature_id = db.scalar(select(Feature.id).where(Feature.code == code))
    if feature_id is None:
        # An empty list would wrongly suggest that no place has it.
        raise RequestValidationError(
            [{"type": "unknown_feature", "loc": ("query", "feature"), "msg": "Unknown feature"}]
        )
    yes = func.count().filter(Report.status == "yes")
    # Counted for one place at a time, so the database can stop once the page is full. Grouping all
    # the reports first gives the same places, but was about 20 times slower for common features.
    return (
        select(yes > func.count() - yes)
        .where(Report.feature_id == feature_id, Report.place_id == Place.id)
        .correlate(Place)
        .scalar_subquery()
    )


@router.get("")
def list_places(query: Annotated[PlaceQuery, Query()], db: DbSession) -> PlacePage:
    """List places, oldest first, a page at a time."""
    # Starting after an ID is fast on any page. OFFSET would read and throw away every earlier
    # row, and would skip or repeat places if some were added or deleted in the meantime.
    statement = select(Place).where(Place.id > query.after).order_by(Place.id)
    if query.city is not None:
        statement = statement.where(func.lower(Place.city) == func.lower(query.city))
    if query.category is not None:
        statement = statement.where(func.lower(Place.category) == func.lower(query.category))
    if query.feature is not None:
        statement = statement.where(has_feature(query.feature, db))

    # Ask for one more than needed. If it's there, so is another page.
    places = db.scalars(statement.limit(query.limit + 1)).all()
    page = places[: query.limit]
    has_more = len(places) > query.limit
    return PlacePage(places=page, next_after=page[-1].id if has_more else None)


@router.get("/{place_id}", responses={404: {"description": "Place not found"}})
def get_place(place_id: PlaceId, db: DbSession) -> PlaceOut:
    """Get one place, with a summary of the reports on it."""
    return describe_place(find_place(place_id, db), db)


@router.post(
    "",
    status_code=201,
    responses={401: {"description": "Not logged in"}},
)
def create_place(
    body: PlaceCreate, user: CurrentUser, db: DbSession, response: Response
) -> PlaceOut:
    """Add a place. It belongs to the user who adds it."""
    place = Place(**body.model_dump(), created_by=user.id)
    db.add(place)
    db.commit()
    response.headers["Location"] = f"/places/{place.id}"
    return describe_place(place, db)


@router.patch(
    "/{place_id}",
    responses={
        401: {"description": "Not logged in"},
        403: {"description": "Not the user who added the place"},
        404: {"description": "Place not found"},
    },
)
def update_place(
    place_id: PlaceId, body: PlaceUpdate, user: CurrentUser, db: DbSession
) -> PlaceOut:
    """Change some of a place's details. Only the user who added it, or an admin, can."""
    place = find_place(place_id, db, lock=True)
    check_can_edit(place, user, "change")
    # exclude_unset leaves out the fields that weren't sent.
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(place, field, value)
    db.flush()
    # Read it back before letting go of the lock, or it could be deleted in between.
    result = describe_place(place, db)
    db.commit()
    return result


@router.delete(
    "/{place_id}",
    status_code=204,
    responses={
        401: {"description": "Not logged in"},
        403: {"description": "Not the user who added the place"},
        404: {"description": "Place not found"},
    },
)
def delete_place(place_id: PlaceId, user: CurrentUser, db: DbSession) -> None:
    """Delete a place and every report on it. Only the user who added it, or an admin, can."""
    place = find_place(place_id, db, lock=True)
    check_can_edit(place, user, "delete")
    db.delete(place)
    db.commit()
