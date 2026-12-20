"""The API's entry point."""

import json
import logging

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import RedirectResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.auth import router as auth_router
from app.db import DbSession
from app.places import router as places_router
from app.reports import router as reports_router

log = logging.getLogger(__name__)

app = FastAPI(title="Accessible Places API", version="0.1.0")
app.include_router(auth_router)
app.include_router(places_router)
app.include_router(reports_router)


@app.exception_handler(RequestValidationError)
def validation_error(request: Request, error: RequestValidationError) -> Response:
    """Like FastAPI's own 422 response, but without repeating the input.

    The input could be a password, or text that can't be encoded. json.dumps escapes anything
    unusual that is left, such as in a field name.
    """
    details = [{k: v for k, v in item.items() if k != "input"} for item in error.errors()]
    content = json.dumps({"detail": jsonable_encoder(details)})
    return Response(content, status_code=422, media_type="application/json")


@app.get("/", include_in_schema=False)
def home() -> RedirectResponse:
    """Send people who open the bare address to the documentation, where they can try the API."""
    return RedirectResponse("/docs")


@app.get("/live")
def live() -> dict[str, str]:
    """Report that the app is running, without using the database.

    For the hosting company's frequent checks. Using /health for those would keep a database that
    sleeps when idle awake all month, and restarting the app wouldn't fix the database anyway.
    """
    return {"status": "ok"}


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
