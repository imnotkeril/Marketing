from uuid import UUID

from pydantic import BaseModel, Field, model_validator


class ICPCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    description: str | None = None
    product_or_icp_text: str | None = Field(
        None,
        min_length=10,
        description="Product description or ICP narrative (required unless parameters is set)",
    )
    parameters: dict | None = Field(None, description="Manual ICP JSON (§2.2); skips Claude when set")
    created_from: str = "description"

    @model_validator(mode="after")
    def require_text_or_parameters(self) -> "ICPCreate":
        if self.parameters is not None:
            return self
        t = (self.product_or_icp_text or "").strip()
        if len(t) < 10:
            raise ValueError("Provide product_or_icp_text (min 10 chars) or parameters for manual ICP")
        return self


class ICPUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    parameters: dict | None = None
    is_active: bool | None = None


class ICPOUT(BaseModel):
    id: UUID
    name: str
    description: str | None
    parameters: dict
    created_from: str | None
    is_active: bool

    class Config:
        from_attributes = True


class SearchRequest(BaseModel):
    limit: int = Field(default=20, ge=1, le=50)
    existing_list_id: UUID | None = Field(None, description="Append results to an existing lead list")


class LeadListCreate(BaseModel):
    name: str
    icp_id: UUID | None = None
    description: str | None = None


class LeadListCompanyUpdate(BaseModel):
    status: str | None = None
    notes: str | None = None


class ScoreRequest(BaseModel):
    company_id: UUID
    icp_id: UUID
