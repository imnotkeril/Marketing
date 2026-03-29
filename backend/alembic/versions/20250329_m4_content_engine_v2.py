"""M4 Content Engine v2 — draft fields, source stats, calendar

Revision ID: 0002
Revises: 0001
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: Union[str, None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "content_sources",
        sa.Column("last_fetched_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "content_sources",
        sa.Column("fetch_interval_minutes", sa.Integer(), server_default="60", nullable=False),
    )
    op.add_column(
        "content_sources",
        sa.Column("total_posts_fetched", sa.Integer(), server_default="0", nullable=False),
    )

    op.add_column("content_drafts", sa.Column("language", sa.Text(), server_default="en", nullable=False))
    op.add_column("content_drafts", sa.Column("generated_images", postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.add_column("content_drafts", sa.Column("selected_image_url", sa.Text(), nullable=True))
    op.add_column("content_drafts", sa.Column("pdf_url", sa.Text(), nullable=True))
    op.add_column("content_drafts", sa.Column("pptx_url", sa.Text(), nullable=True))
    op.add_column("content_drafts", sa.Column("video_idea", postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.add_column("content_drafts", sa.Column("video_script", sa.Text(), nullable=True))
    op.add_column("content_drafts", sa.Column("video_format", sa.Text(), nullable=True))
    op.add_column("content_drafts", sa.Column("video_duration_seconds", sa.Integer(), nullable=True))
    op.add_column("content_drafts", sa.Column("video_style", sa.Text(), nullable=True))

    op.create_table(
        "content_calendar_entries",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("draft_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("platform", sa.Text(), nullable=False),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.Text(), server_default="scheduled", nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["draft_id"], ["content_drafts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_calendar_scheduled", "content_calendar_entries", ["scheduled_at"], unique=False)
    op.create_index("idx_calendar_draft", "content_calendar_entries", ["draft_id"], unique=False)


def downgrade() -> None:
    op.drop_index("idx_calendar_draft", table_name="content_calendar_entries")
    op.drop_index("idx_calendar_scheduled", table_name="content_calendar_entries")
    op.drop_table("content_calendar_entries")

    op.drop_column("content_drafts", "video_style")
    op.drop_column("content_drafts", "video_duration_seconds")
    op.drop_column("content_drafts", "video_format")
    op.drop_column("content_drafts", "video_script")
    op.drop_column("content_drafts", "video_idea")
    op.drop_column("content_drafts", "pptx_url")
    op.drop_column("content_drafts", "pdf_url")
    op.drop_column("content_drafts", "selected_image_url")
    op.drop_column("content_drafts", "generated_images")
    op.drop_column("content_drafts", "language")

    op.drop_column("content_sources", "total_posts_fetched")
    op.drop_column("content_sources", "fetch_interval_minutes")
    op.drop_column("content_sources", "last_fetched_at")
