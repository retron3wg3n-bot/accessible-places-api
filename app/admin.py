"""Make someone an admin, or stop them being one:

    python -m app.admin grant ann@example.com
    python -m app.admin revoke ann@example.com

There is deliberately no way to do this through the API, so nobody can promote themselves.
"""

import argparse
import sys

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.models import User


def set_admin(db: Session, email: str, is_admin: bool) -> User | None:
    """Returns the user, or None if nobody has registered with this email."""
    user = db.scalar(select(User).where(func.lower(User.email) == func.lower(email)))
    if user is not None:
        user.is_admin = is_admin
        db.commit()
    return user


def main() -> None:
    parser = argparse.ArgumentParser(description="Choose who is an admin.")
    parser.add_argument("action", choices=["grant", "revoke"])
    parser.add_argument("email")
    args = parser.parse_args()

    with SessionLocal() as db:
        user = set_admin(db, args.email, args.action == "grant")
        if user is None:
            sys.exit("Nobody has registered with that email.")
        # Emails aren't confirmed, so someone else could have registered with it first.
        print(f"User {user.id}, registered {user.created_at:%Y-%m-%d %H:%M %Z}.")
        print("Now an admin." if user.is_admin else "Not an admin.")


if __name__ == "__main__":
    main()
