import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, Text, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db.base import Base


class CompanyIntelligence(Base):
    __tablename__ = "company_intelligence"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )

    raw_perplexity_data: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    raw_grok_data: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    recent_news: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    funding_info: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    key_people: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    hiring_signals: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    product_updates: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    social_mentions: Mapped[list | None] = mapped_column(JSONB, nullable=True)

    triggers: Mapped[list] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    trigger_summary: Mapped[str | None] = mapped_column(Text, nullable=True)

    contact_score: Mapped[int] = mapped_column(Integer, default=0)
    contact_score_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    recommended_angle: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    company = relationship("Company", back_populates="intelligence_reports")
