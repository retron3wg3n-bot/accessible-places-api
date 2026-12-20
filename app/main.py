"""The API's entry point."""

import logging
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db import get_db

log = logging.getLogger(__name__)

app = FastAPI(title="Accessible Places API", version="0.1.0")


@app.get("/health")
def health(db: Annotated[Session, Depends(get_db)]) -> dict[str, str]:
    """Report whether the app can reach its database. Returns 503 if it can't."""
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError as error:
        # Log the details, but don't send them to the caller.
        log.exception("Health check failed")
        raise HTTPException(status_code=503, detail="Database unavailable") from error
    return {"status": "ok"}
