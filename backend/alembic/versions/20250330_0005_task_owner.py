"""add owner column to tasks table

Revision ID: 0005
Revises: 0004
Create Date: 2025-03-30
"""

from alembic import op
import sqlalchemy as sa

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("tasks", sa.Column("owner", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("tasks", "owner")
