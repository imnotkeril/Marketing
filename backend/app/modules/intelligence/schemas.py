from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class AnalyzeRequest(BaseModel):
    company: str = Field(..., min_length=1, max_length=500)
    domain: str | None = Field(None, max_length=255)


class TriggerItem(BaseModel):
    type: str
    title: str
    date: str | None = None
    weight: str
    source: str | None = None


class CompanyBrief(BaseModel):
    id: UUID
    name: str
    domain: str | None
    industry: str | None
    size: str | None


class IntelligenceResponse(BaseModel):
    company: CompanyBrief
    contact_score: int
    contact_score_reason: str | None
    recommended_angle: str | None
    triggers: list[dict[str, Any]]
    key_people: list[Any]
    recent_news: list[Any]
    funding_info: dict[str, Any] | None
    social_mentions: list[Any]
    cached: bool
    generated_at: datetime


class BatchAnalyzeRequest(BaseModel):
    items: list[AnalyzeRequest] = Field(..., min_length=1, max_length=10)
