"""Endpoints for places."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Response

from app.auth import CurrentUser
from app.db import DbSession
from app.models import Place
from app.schemas import PlaceCreate, PlaceOut, PlaceUpdate

router = APIRouter(prefix="/places", tags=["places"])

# The largest value PostgreSQL's integer type can hold. Without a limit, a bigger number would
# reach the database and cause a 500 error.
MAX_ID = 2_147_483_647

PlaceId = Annotated[int, Path(ge=1, le=MAX_ID)]


@router.get(
    "/{place_id}",
    response_model=PlaceOut,
    responses={404: {"description": "Place not found"}},
)
def get_place(place_id: PlaceId, db: DbSession) -> Place:
    """Get one place."""
    place = db.get(Place, place_id)
    if place is None:
        raise HTTPException(status_code=404, detail="Place not found")
    return place


@router.post(
    "",
    response_model=PlaceOut,
    status_code=201,
    responses={401: {"description": "Not logged in"}},
)
def create_place(body: PlaceCreate, user: CurrentUser, db: DbSession, response: Response) -> Place:
    """Add a place. It belongs to the user who adds it."""
    place = Place(**body.model_dump(), created_by=user.id)
    db.add(place)
    db.commit()
    response.headers["Location"] = f"/places/{place.id}"
    return place


@router.patch(
    "/{place_id}",
    response_model=PlaceOut,
    responses={
        401: {"description": "Not logged in"},
        403: {"description": "Not the user who added the place"},
        404: {"description": "Place not found"},
    },
)
def update_place(place_id: PlaceId, body: PlaceUpdate, user: CurrentUser, db: DbSession) -> Place:
    """Change some of a place's details. Only the user who added it can."""
    place = get_place(place_id, db)
    # Places with no owner, such as the samples, can't be changed by anyone.
    if place.created_by != user.id:
        raise HTTPException(
            status_code=403, detail="Only the person who added a place can change it"
        )
    # exclude_unset leaves out the fields that weren't sent.
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(place, field, value)
    db.commit()
    return place
