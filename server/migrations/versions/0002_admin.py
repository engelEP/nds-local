"""Server settings and account labels.

Revision ID: 0002_admin
Revises: 0001_initial
Create Date: 2026-12-25
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002_admin"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "settings",
        sa.Column("key", sa.Text(), primary_key=True),
        sa.Column("value", sa.Text(), nullable=False),
    )
    op.add_column("accounts", sa.Column("label", sa.Text(), nullable=False, server_default=""))


def downgrade() -> None:
    # A plain DROP COLUMN. Rebuilding accounts would break the profiles foreign key.
    op.drop_column("accounts", "label")
    op.drop_table("settings")
