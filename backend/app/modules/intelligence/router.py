from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.db.session import get_db
from app.core.deps import optional_api_key
from app.modules.intelligence import service
from app.core.db.models.company import Company
from app.modules.intelligence.schemas import AnalyzeRequest, BatchAnalyzeRequest

router = APIRouter(prefix="/intelligence", tags=["intelligence"])
Auth = Annotated[None, Depends(optional_api_key)]


@router.post("/analyze")
async def analyze_company(
    _: Auth,
    body: AnalyzeRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return await service.run_analyze(db, body.company.strip(), body.domain.strip() if body.domain else None)


@router.post("/batch")
async def batch_analyze(
    _: Auth,
    body: BatchAnalyzeRequest,
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    out = []
    for item in body.items:
        out.append(
            await service.run_analyze(db, item.company.strip(), item.domain.strip() if item.domain else None)
        )
    return out


@router.get("/trending")
def trending(
    _: Auth,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return {"items": service.trending_companies(db)}


@router.get("/companies/recent")
def list_companies_recent(
    _: Auth,
    limit: int = Query(40, ge=1, le=200),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rows = (
        db.query(Company)
        .order_by(Company.last_enriched_at.desc().nulls_last(), Company.created_at.desc())
        .limit(limit)
        .all()
    )
    return {
        "items": [
            {
                "id": str(c.id),
                "name": c.name,
                "domain": c.domain,
                "contact_score": c.contact_score,
                "industry": c.industry,
                "status": c.status,
            }
            for c in rows
        ]
    }


@router.get("/{company_id}")
def get_intelligence(
    _: Auth,
    company_id: UUID,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    data = service.get_latest_intelligence(db, company_id)
    if not data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No intelligence for company")
    return data


@router.get("/{company_id}/triggers")
def get_triggers(
    _: Auth,
    company_id: UUID,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    data = service.get_latest_intelligence(db, company_id)
    if not data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No intelligence for company")
    return {"triggers": data.get("triggers", [])}


@router.post("/{company_id}/refresh")
async def refresh_intelligence(
    _: Auth,
    company_id: UUID,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    from app.core.db.models.company import Company

    comp = db.get(Company, company_id)
    if not comp:
        raise HTTPException(status_code=404, detail="Company not found")
    return await service.run_analyze(db, comp.name, comp.domain, skip_cache=True)
