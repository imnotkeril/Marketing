"""Style presets: target_platform, word_count_hint, category

Revision ID: 0004
Revises: 0003
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: Union[str, None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("content_style_presets", sa.Column("target_platform", sa.Text(), nullable=True))
    op.add_column("content_style_presets", sa.Column("word_count_hint", sa.Integer(), nullable=True))
    op.add_column("content_style_presets", sa.Column("category", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("content_style_presets", "category")
    op.drop_column("content_style_presets", "word_count_hint")
    op.drop_column("content_style_presets", "target_platform")
