"""Add admins

Revision ID: fdac3a76240c
Revises: 9ec217e7d621
Create Date: 2026-12-20 05:22:47.381406
"""

import sqlalchemy as sa
from alembic import op

revision: str = "fdac3a76240c"
down_revision: str | None = "9ec217e7d621"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("is_admin", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("users", "is_admin")
