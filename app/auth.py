"""Endpoints for accounts, and the check that a user is logged in."""

from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.config import settings
from app.db import DbSession
from app.limits import client_key, count_attempt, uncount_attempt
from app.models import User
from app.schemas import LoginIn, TokenOut, UserCreate, UserOut
from app.security import (
    DUMMY_HASH,
    create_access_token,
    hash_password,
    read_access_token,
    verify_password,
)

router = APIRouter(prefix="/auth", tags=["auth"])

# auto_error=False, so that a missing token gets the same reply as a bad one.
bearer = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)], db: DbSession
) -> User:
    """The logged-in user. Replies with a 401 if there isn't one."""
    user_id = read_access_token(credentials.credentials) if credentials else None
    # Look the user up each time, because the account may have been deleted since they logged in.
    user = db.get(User, user_id) if user_id is not None else None
    if user is None:
        raise HTTPException(
            status_code=401, detail="Not logged in", headers={"WWW-Authenticate": "Bearer"}
        )
    return user


# Endpoints that need a login ask for the user by giving a parameter this type.
CurrentUser = Annotated[User, Depends(get_current_user)]


@router.post(
    "/register",
    response_model=UserOut,
    status_code=201,
    responses={
        409: {"description": "Email already registered"},
        429: {"description": "Too many attempts"},
    },
)
def register(body: UserCreate, request: Request, db: DbSession) -> User:
    """Create an account. Limited to 5 attempts an hour from one address."""
    count_attempt(client_key("register", request), 5, timedelta(hours=1), db)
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


@router.post(
    "/login",
    responses={
        401: {"description": "Incorrect email or password"},
        429: {"description": "Too many attempts"},
    },
)
def login(body: LoginIn, request: Request, db: DbSession, response: Response) -> TokenOut:
    """Exchange an email and password for a token.

    Limited to 10 attempts a minute from one address, and 10 failures in 15 minutes for one email.
    """
    count_attempt(client_key("login", request), 10, timedelta(minutes=1), db)
    # This stops many addresses from guessing one person's password. It also lets someone block
    # another person's logins by failing on purpose, so the window is short.
    email_key = f"login:email:{body.email.lower()}"
    count_attempt(email_key, 10, timedelta(minutes=15), db)

    user = db.scalar(select(User).where(func.lower(User.email) == func.lower(body.email)))
    # Always check a hash. Otherwise unknown emails would get a faster reply, and the time alone
    # would show who has an account.
    user_id, password_hash = (user.id, user.password_hash) if user else (None, DUMMY_HASH)
    # Give the database connection back first. Logins waiting for their turn to hash would
    # otherwise hold every connection, and stop the whole API.
    db.commit()
    correct = verify_password(body.password.get_secret_value(), password_hash)
    if user_id is None or not correct:
        raise HTTPException(
            status_code=401,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    uncount_attempt(email_key, db)
    # Browsers and proxies mustn't keep a copy of the token.
    response.headers["Cache-Control"] = "no-store"
    return TokenOut(
        access_token=create_access_token(user_id), expires_in=settings.access_token_minutes * 60
    )
