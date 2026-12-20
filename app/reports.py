"""Endpoints for accessibility reports."""

from fastapi import APIRouter, HTTPException
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from app.auth import CurrentUser
from app.db import DbSession
from app.models import Feature, Report
from app.places import PlaceId, find_place
from app.schemas import FeatureCode, ReportIn, ReportOut

router = APIRouter(prefix="/places/{place_id}/reports", tags=["reports"])


@router.put(
    "/{feature}",
    responses={
        401: {"description": "Not logged in"},
        404: {"description": "Place or feature not found"},
    },
)
def send_report(
    place_id: PlaceId, feature: FeatureCode, body: ReportIn, user: CurrentUser, db: DbSession
) -> ReportOut:
    """Say whether a place has a feature. Sending it again replaces your earlier report."""
    # Replies with a 404 if there's no such place. This lock stops the place from being deleted
    # before the report is saved, but lets other people report on it at the same time.
    find_place(place_id, db, lock={"read": True, "key_share": True})
    feature_id = db.scalar(select(Feature.id).where(Feature.code == feature))
    if feature_id is None:
        raise HTTPException(status_code=404, detail="Feature not found")

    # Insert or update in one statement. Looking for an existing report first would let two
    # requests at the same moment both find nothing, and the second insert would fail.
    values = {"status": body.status, "note": body.note}
    statement = (
        insert(Report)
        .values(user_id=user.id, place_id=place_id, feature_id=feature_id, **values)
        .on_conflict_do_update(
            constraint="uq_reports_place_feature_user",
            # The model's onupdate doesn't apply to this kind of update, so set the time here.
            set_=values | {"updated_at": func.now()},
        )
        .returning(Report.updated_at)
    )
    updated_at = db.scalar(statement)
    db.commit()
    return ReportOut(feature=feature, updated_at=updated_at, **values)
