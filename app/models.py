"""Database tables."""

from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    MetaData,
    String,
    UniqueConstraint,
    false,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    # Predictable constraint names, so later migrations can refer to them.
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(table_name)s_%(column_0_name)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s",
            "pk": "pk_%(table_name)s",
        }
    )


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254))
    # Only ever a hash. The password itself is never stored.
    password_hash: Mapped[str] = mapped_column(String(255))
    # Admins can change and delete any place. Only app/admin.py sets this, never the API.
    is_admin: Mapped[bool] = mapped_column(server_default=false())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    # Ann@example.com and ann@example.com are the same account.
    __table_args__ = (Index("uq_users_email_lower", func.lower(email), unique=True),)


class Place(Base):
    __tablename__ = "places"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    address: Mapped[str] = mapped_column(String(300))
    city: Mapped[str] = mapped_column(String(100))
    category: Mapped[str] = mapped_column(String(50))
    # A place is useful to everyone, so it stays when the account that added it is deleted.
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    # For GET /places. With the ID second, each page can be read from the index already in order.
    __table_args__ = (
        Index("ix_places_city_lower_id", func.lower(city), id),
        Index("ix_places_category_lower_id", func.lower(category), id),
    )


class Feature(Base):
    """Something a place may have, such as a step-free entrance."""

    __tablename__ = "features"

    id: Mapped[int] = mapped_column(primary_key=True)
    # The code is for programs and never changes. The label is for people and can.
    code: Mapped[str] = mapped_column(String(50), unique=True)
    label: Mapped[str] = mapped_column(String(100))


class Report(Base):
    """What one user says about one feature of one place."""

    __tablename__ = "reports"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Indexed so that deleting a user doesn't scan every report.
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    place_id: Mapped[int] = mapped_column(ForeignKey("places.id", ondelete="CASCADE"))
    # A feature can't be deleted while reports use it.
    feature_id: Mapped[int] = mapped_column(ForeignKey("features.id", ondelete="RESTRICT"))
    status: Mapped[str] = mapped_column(String(10))
    note: Mapped[str | None] = mapped_column(String(500))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        # place_id comes first so that this index also finds all the reports for a place.
        UniqueConstraint("place_id", "feature_id", "user_id", name="uq_reports_place_feature_user"),
        CheckConstraint("status IN ('yes', 'no', 'broken')", name="status_valid"),
    )


class RateLimit(Base):
    """How many times something has been tried in the current time window. See app/limits.py."""

    __tablename__ = "rate_limits"

    # A SHA-256 hash of what is being limited, such as logins from one address.
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    attempts: Mapped[int]
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
