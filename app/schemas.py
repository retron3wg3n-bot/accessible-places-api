"""What the API accepts and returns. Kept apart from the tables, so a new column stays private
until someone chooses to add it here."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr, StringConstraints


def line(max_length: int) -> StringConstraints:
    """Rules for one line of text: spaces trimmed, not blank, and no control characters.

    PostgreSQL can't store the null character, so it has to be stopped here.
    """
    return StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=max_length,
        pattern=r"^[^\x00-\x1f\x7f]*$",
    )


# The largest value PostgreSQL's integer type can hold. Without a limit, a bigger number would
# reach the database and cause a 500 error.
MAX_ID = 2_147_483_647

# The limits match the columns in app/models.py. A test checks that they still do.
Name = Annotated[str, line(200)]
Address = Annotated[str, line(300)]
City = Annotated[str, line(100)]
Category = Annotated[str, line(50)]
FeatureCode = Annotated[str, StringConstraints(max_length=50, pattern=r"^[a-z0-9_]+$")]


class PlaceCreate(BaseModel):
    # Reject unknown fields, so a misspelled one is an error instead of being ignored.
    model_config = ConfigDict(extra="forbid")

    name: Name
    address: Address
    city: City
    category: Category


class PlaceUpdate(BaseModel):
    """Changes to a place. Fields that are left out stay as they are."""

    model_config = ConfigDict(extra="forbid")

    # None only means "not sent". The types don't allow it, so sending null is an error.
    name: Name = None
    address: Address = None
    city: City = None
    category: Category = None


class FeatureSummary(BaseModel):
    """How many people reported each status for one feature of a place.

    These are counts, not a verdict: one new "broken" can matter more than several old "yes"es.
    """

    # Lets Pydantic build this from a database row.
    model_config = ConfigDict(from_attributes=True)

    code: str
    label: str
    yes: int
    no: int
    broken: int
    last_reported_at: datetime | None


class PlaceBasics(BaseModel):
    """A place as it appears in a list."""

    # Lets Pydantic build this from a Place database object.
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    address: str
    city: str
    category: str
    created_at: datetime


class PlaceQuery(BaseModel):
    """What GET /places accepts after the question mark."""

    # A misspelled filter must be an error. Ignoring it would return every place.
    model_config = ConfigDict(extra="forbid")

    city: City = Field(default=None, description="Upper and lower case don't matter")
    category: Category = Field(default=None, description="Upper and lower case don't matter")
    feature: FeatureCode = Field(
        default=None,
        description="A feature's code, such as `elevator`. Lists places where more people reported "
        "`yes` than `no` and `broken` combined, however old the reports are.",
    )
    limit: int = Field(default=20, ge=1, le=100, description="Places per page")
    after: int = Field(
        default=0, ge=0, le=MAX_ID, description="To get the next page, send `next_after` here"
    )


class PlacePage(BaseModel):
    places: list[PlaceBasics]
    # None means that this is the last page.
    next_after: int | None


class PlaceOut(PlaceBasics):
    # Every feature is listed. All zeros means that nobody has reported on it yet.
    features: list[FeatureSummary]


class UserCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    # Length matters more than symbols. The upper limit stops huge passwords from tying up the
    # server. SecretStr keeps the password out of logs and error messages.
    password: Annotated[SecretStr, Field(min_length=12, max_length=128)]


class LoginIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    # No minimum: a short password is just a wrong one.
    password: Annotated[SecretStr, Field(max_length=128)]


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    # In seconds.
    expires_in: int


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    created_at: datetime


# The database checks these too. See Report in app/models.py.
Status = Literal["yes", "no", "broken"]


class ReportIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Status
    note: Annotated[str, line(500)] | None = None


class ReportOut(BaseModel):
    """A report, without saying who sent it."""

    feature: str
    status: Status
    note: str | None
    updated_at: datetime
