"""Endpoints for places."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Response

from app.db import DbSession
from app.models import Place
from app.schemas import PlaceCreate, PlaceOut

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


@router.post("", response_model=PlaceOut, status_code=201)
def create_place(body: PlaceCreate, db: DbSession, response: Response) -> Place:
    """Add a place."""
    # TODO: require a login and set created_by. Don't deploy before then.
    place = Place(**body.model_dump())
    db.add(place)
    db.commit()
    response.headers["Location"] = f"/places/{place.id}"
    return place
