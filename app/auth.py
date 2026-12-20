"""Endpoints for accounts."""

from fastapi import APIRouter, HTTPException
from sqlalchemy.exc import IntegrityError

from app.db import DbSession
from app.models import User
from app.schemas import UserCreate, UserOut
from app.security import hash_password

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/register",
    response_model=UserOut,
    status_code=201,
    responses={409: {"description": "Email already registered"}},
)
def register(body: UserCreate, db: DbSession) -> User:
    """Create an account."""
    user = User(email=body.email, password_hash=hash_password(body.password.get_secret_value()))
    db.add(user)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        # Don't check for the email first: two requests could both pass that check before either
        # saved. The unique index lets only one of them through.
        if error.orig.diag.constraint_name == "uq_users_email_lower":
            raise HTTPException(status_code=409, detail="Email already registered") from None
        raise
    return user
