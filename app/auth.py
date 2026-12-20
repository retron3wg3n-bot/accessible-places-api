"""Endpoints for accounts."""

from fastapi import APIRouter, HTTPException, Response
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.config import settings
from app.db import DbSession
from app.models import User
from app.schemas import LoginIn, TokenOut, UserCreate, UserOut
from app.security import DUMMY_HASH, create_access_token, hash_password, verify_password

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


@router.post("/login", responses={401: {"description": "Incorrect email or password"}})
def login(body: LoginIn, db: DbSession, response: Response) -> TokenOut:
    """Exchange an email and password for a token."""
    user = db.scalar(select(User).where(func.lower(User.email) == func.lower(body.email)))
    # Always check a hash. Otherwise unknown emails would get a faster reply, and the time alone
    # would show who has an account.
    password_hash = user.password_hash if user else DUMMY_HASH
    correct = verify_password(body.password.get_secret_value(), password_hash)
    if user is None or not correct:
        raise HTTPException(
            status_code=401,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    # Browsers and proxies mustn't keep a copy of the token.
    response.headers["Cache-Control"] = "no-store"
    return TokenOut(
        access_token=create_access_token(user.id), expires_in=settings.access_token_minutes * 60
    )
