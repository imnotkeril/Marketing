from datetime import date
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field


class DealCreate(BaseModel):
    company_id: UUID | None = None
    name: str
    stage: str = "lead"
    value: Decimal | None = None
    currency: str = "USD"
    expected_close_date: date | None = None
    source: str | None = "prospecting"
    owner: str | None = None


class DealUpdate(BaseModel):
    stage: str | None = None
    value: Decimal | None = None
    probability: int | None = None
    deal_score: int | None = None
    expected_close_date: date | None = None
    lost_reason: str | None = None


class StageUpdate(BaseModel):
    """§7 PUT /deals/{id}/stage"""

    stage: str = Field(..., min_length=1, max_length=80)


class DealNotesRequest(BaseModel):
    """§7 POST /deals/{id}/notes"""

    raw_notes: str = Field(..., min_length=3)


class MeetingNotesRequest(BaseModel):
    """Legacy body shape (deal_id in JSON)."""

    raw_notes: str = Field(..., min_length=3)
    deal_id: UUID


class TaskCreate(BaseModel):
    deal_id: UUID
    title: str
    due_date: date | None = None
    priority: str = "medium"
    owner: str | None = None
