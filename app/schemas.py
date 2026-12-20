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


class PlaceCreate(BaseModel):
    # Reject unknown fields, so a misspelled one is an error instead of being ignored.
    model_config = ConfigDict(extra="forbid")

    # The limits match the columns in app/models.py. A test checks that they still do.
    name: Annotated[str, line(200)]
    address: Annotated[str, line(300)]
    city: Annotated[str, line(100)]
    category: Annotated[str, line(50)]


class PlaceOut(BaseModel):
    # Lets FastAPI build this from a Place database object.
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    address: str
    city: str
    category: str
    created_at: datetime
