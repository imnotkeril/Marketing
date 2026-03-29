from typing import Self
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator


class ContentSourceCreate(BaseModel):
    name: str
    source_type: str = "rss"
    config: dict | None = None
    fetch_interval_minutes: int | None = Field(None, ge=5, le=10080)


class RawPostCreate(BaseModel):
    source: str
    source_id: str
    raw_text: str
    post_date: str
    source_url: str | None = None


class DraftSynthesizeRequest(BaseModel):
    topic: str = Field(..., min_length=1)
    raw_post_ids: list[UUID] = Field(default_factory=list)
    output_format: str = "linkedin_post"
    language: str = "en"
    manual_context: str | None = None
    style_preset_id: UUID | None = None
    style_instructions: str | None = None

    @field_validator("topic")
    @classmethod
    def topic_strip(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("topic is required")
        return s

    @model_validator(mode="after")
    def need_material(self) -> Self:
        has_posts = len(self.raw_post_ids) > 0
        has_manual = bool(self.manual_context and self.manual_context.strip())
        if not has_posts and not has_manual:
            raise ValueError("Select raw posts and/or provide manual context / theme text")
        return self


class DraftSynthesizeBatchRequest(BaseModel):
    topic: str = Field(..., min_length=1)
    raw_post_ids: list[UUID] = Field(default_factory=list)
    formats: list[str] = Field(..., min_length=1)
    language: str = "en"
    manual_context: str | None = None
    style_preset_id: UUID | None = None
    style_instructions: str | None = None

    @model_validator(mode="after")
    def need_material(self) -> Self:
        has_posts = len(self.raw_post_ids) > 0
        has_manual = bool(self.manual_context and self.manual_context.strip())
        if not has_posts and not has_manual:
            raise ValueError("Select raw posts and/or provide manual context")
        return self


class DraftVideoGenerateRequest(BaseModel):
    video_format: str = "shorts"  # shorts | short | medium | long
    video_style: str = "screencast"  # screencast | text_animation | talking_head
    language: str = "en"
    generate_idea: bool = True
    generate_script: bool = True
    regenerate_hook_only: bool = False


class DraftPatchRequest(BaseModel):
    status: str | None = None
    topic: str | None = None
    body: str | None = None
    tags: list[str] | None = None
    language: str | None = None


class CalendarEntryCreate(BaseModel):
    draft_id: UUID
    platform: str
    scheduled_at: str  # ISO datetime
    status: str = "scheduled"
    notes: str | None = None


class CalendarEntryPatch(BaseModel):
    scheduled_at: str | None = None
    status: str | None = None
    platform: str | None = None
    notes: str | None = None


class ContentSourcePatch(BaseModel):
    name: str | None = None
    config: dict | None = None
    fetch_interval_minutes: int | None = Field(None, ge=5, le=10080)


class StylePresetCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    instructions: str = Field(..., min_length=1, max_length=32000)
    target_platform: str | None = Field(default=None, max_length=100)
    word_count_hint: int | None = Field(default=None, ge=1, le=100000)
    category: str | None = Field(default=None, max_length=200)


class StylePresetPatch(BaseModel):
    name: str | None = None
    instructions: str | None = None
    target_platform: str | None = None
    word_count_hint: int | None = None
    category: str | None = None


class StylePresetAIGenerate(BaseModel):
    description: str = Field(..., min_length=3, max_length=4000)
    target_platform: str = Field(default="universal", max_length=100)
    language: str = "en"


class RawPostManualCreate(BaseModel):
    raw_text: str = Field(..., min_length=1, max_length=100000)
    source_label: str = Field(default="pasted", max_length=200)
    source_url: str | None = Field(default=None, max_length=2000)
    category: str | None = Field(default=None, max_length=200)


class RawPostFromUrlCreate(BaseModel):
    url: str = Field(..., min_length=8, max_length=2000)
    label: str = Field(default="imported-url", max_length=200)
