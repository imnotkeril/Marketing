from uuid import UUID

from pydantic import BaseModel, Field


class ContactIn(BaseModel):
    name: str | None = None
    role: str | None = None
    recent_post: str | None = None
    email: str | None = None
    linkedin: str | None = None


class GenerateRequest(BaseModel):
    company_id: UUID
    contact: ContactIn | None = None
    platform: str = "email"
    tone: str = "professional"
    language: str = "en"
    message_type: str = "cold_email"
    product_description: str | None = None
    cta_type: str = "book a 15-min call"
    previous_message_body: str | None = Field(None, description="§3.2 follow-up: prior message text")
    followup_angle: str | None = Field(None, description="e.g. social_proof, new_trigger")
    ab_variant: str | None = Field(None, description="A/B label stored in generation_context")


class SequenceCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=300)
    company_id: UUID | None = None
    contact: ContactIn | None = None


class MessageEdit(BaseModel):
    subject: str | None = None
    body: str | None = None
    scheduled_at: str | None = Field(None, description="ISO datetime to schedule the message")
    status: str | None = Field(None, description="Override status: draft, scheduled, sent, replied, bounced")


class SequenceMessageCreate(BaseModel):
    """Save generated or edited content as a step in a sequence."""

    platform: str
    body: str = Field(..., min_length=1)
    subject: str | None = None
    step_number: int | None = None
    generation_context: dict | None = None
    ab_variant: str | None = None
    scheduled_at: str | None = Field(None, description="ISO datetime to schedule")
    day_offset: int | None = Field(None, ge=0, description="§3.1 day offset from sequence start (1, 5, 12, 20)")


class BatchGenerateRequest(BaseModel):
    company_ids: list[UUID] = Field(..., min_length=1, max_length=10)
    contact: ContactIn | None = None
    platform: str = "email"
    tone: str = "professional"
    language: str = "en"
    message_type: str = "cold_email"
    product_description: str | None = None
    cta_type: str = "book a 15-min call"
    ab_variant: str | None = None
