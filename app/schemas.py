"""What the API accepts and returns. Kept apart from the tables, so a new column stays private
until someone chooses to add it here."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class PlaceOut(BaseModel):
    # Lets FastAPI build this from a Place database object.
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    address: str
    city: str
    category: str
    created_at: datetime
