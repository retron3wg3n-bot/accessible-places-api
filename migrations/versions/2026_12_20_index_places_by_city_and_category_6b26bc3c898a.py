"""Index places by city and category

Revision ID: 6b26bc3c898a
Revises: de2789c82f0d
Create Date: 2026-12-20 03:40:43.183169
"""

import sqlalchemy as sa
from alembic import op

revision: str = "6b26bc3c898a"
down_revision: str | None = "de2789c82f0d"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_index(
        "ix_places_category_lower_id",
        "places",
        [sa.literal_column("lower(category)"), "id"],
        unique=False,
    )
    op.create_index(
        "ix_places_city_lower_id", "places", [sa.literal_column("lower(city)"), "id"], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_places_city_lower_id", table_name="places")
    op.drop_index("ix_places_category_lower_id", table_name="places")
