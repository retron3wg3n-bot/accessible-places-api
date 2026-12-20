"""What the API accepts and returns. Kept apart from the tables, so a new column stays private
until someone chooses to add it here."""

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints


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


# The limits match the columns in app/models.py. A test checks that they still do.
Name = Annotated[str, line(200)]
Address = Annotated[str, line(300)]
City = Annotated[str, line(100)]
Category = Annotated[str, line(50)]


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


class PlaceOut(BaseModel):
    # Lets FastAPI build this from a Place database object.
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    address: str
    city: str
    category: str
    created_at: datetime
