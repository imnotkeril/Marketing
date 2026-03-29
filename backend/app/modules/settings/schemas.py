from pydantic import BaseModel, Field


class RuntimeLlmKeysBody(BaseModel):
    openai_api_key: str | None = Field(None, description="Set to empty string to clear override")
    anthropic_api_key: str | None = None
    perplexity_api_key: str | None = None
    xai_api_key: str | None = None
