"""The API's entry point."""

import logging

from fastapi import FastAPI, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.db import DbSession
from app.places import router as places_router

log = logging.getLogger(__name__)

app = FastAPI(title="Accessible Places API", version="0.1.0")
app.include_router(places_router)


@app.get("/health")
def health(db: DbSession) -> dict[str, str]:
    """Report whether the app can reach its database. Returns 503 if it can't."""
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError as error:
        # Log the details, but don't send them to the caller.
        log.exception("Health check failed")
        raise HTTPException(status_code=503, detail="Database unavailable") from error
    return {"status": "ok"}
