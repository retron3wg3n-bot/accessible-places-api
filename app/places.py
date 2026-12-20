"""Endpoints for places."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Response
from sqlalchemy import and_, func, select

from app.auth import CurrentUser
from app.db import DbSession
from app.models import Feature, Place, Report
from app.schemas import FeatureSummary, PlaceCreate, PlaceOut, PlaceUpdate

router = APIRouter(prefix="/places", tags=["places"])

# The largest value PostgreSQL's integer type can hold. Without a limit, a bigger number would
# reach the database and cause a 500 error.
MAX_ID = 2_147_483_647

PlaceId = Annotated[int, Path(ge=1, le=MAX_ID)]


def find_place(place_id: int, db: DbSession) -> Place:
    """The place with this ID. Replies with a 404 if there isn't one."""
    place = db.get(Place, place_id)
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


def describe_place(place: Place, db: DbSession) -> PlaceOut:
    return PlaceOut(
        id=place.id,
        name=place.name,
        address=place.address,
        city=place.city,
        category=place.category,
        created_at=place.created_at,
        features=summarize_features(place.id, db),
    )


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
    """Change some of a place's details. Only the user who added it can."""
    place = find_place(place_id, db)
    # Places with no owner, such as the samples, can't be changed by anyone.
    if place.created_by != user.id:
        raise HTTPException(
            status_code=403, detail="Only the person who added a place can change it"
        )
    # exclude_unset leaves out the fields that weren't sent.
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(place, field, value)
    db.commit()
    return describe_place(place, db)
