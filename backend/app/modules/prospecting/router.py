from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.db.session import get_db
from app.core.deps import optional_api_key
from app.core.db.models.prospecting import ICPProfile, LeadList, LeadListCompany
from app.modules.prospecting import service
from app.modules.prospecting.schemas import (
    ICPCreate,
    ICPUpdate,
    LeadListCompanyUpdate,
    LeadListCreate,
    ScoreRequest,
    SearchRequest,
)

router = APIRouter(prefix="/prospecting", tags=["prospecting"])
Auth = Annotated[None, Depends(optional_api_key)]


@router.post("/icp")
async def create_icp(_: Auth, body: ICPCreate, db: Session = Depends(get_db)) -> dict[str, Any]:
    if body.parameters is not None:
        icp = service.create_icp_manual(
            db,
            body.name,
            body.parameters,
            description=body.description,
            created_from=body.created_from or "manual",
        )
    else:
        assert body.product_or_icp_text is not None
        icp = await service.build_icp_from_text(
            db, body.name, body.product_or_icp_text, body.created_from or "description"
        )
    return {"id": str(icp.id), "name": icp.name, "parameters": icp.parameters}


@router.get("/icp")
def list_icp(_: Auth, db: Session = Depends(get_db)) -> dict[str, Any]:
    rows = db.query(ICPProfile).order_by(ICPProfile.created_at.desc()).all()
    return {
        "items": [
            {
                "id": str(r.id),
                "name": r.name,
                "description": r.description,
                "parameters": r.parameters,
                "is_active": r.is_active,
                "created_from": r.created_from,
            }
            for r in rows
        ]
    }


@router.put("/icp/{icp_id}")
def update_icp(
    _: Auth,
    icp_id: UUID,
    body: ICPUpdate,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    icp = db.get(ICPProfile, icp_id)
    if not icp:
        raise HTTPException(404, "ICP not found")
    if body.name is not None:
        icp.name = body.name
    if body.description is not None:
        icp.description = body.description
    if body.parameters is not None:
        icp.parameters = body.parameters
    if body.is_active is not None:
        icp.is_active = body.is_active
    db.commit()
    return {"id": str(icp.id)}


@router.post("/icp/{icp_id}/search")
async def icp_search(
    _: Auth,
    icp_id: UUID,
    body: SearchRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        lst = await service.search_companies_by_icp(db, icp_id, body.limit, existing_list_id=body.existing_list_id)
    except ValueError as e:
        raise HTTPException(404, str(e)) from e
    return {"lead_list_id": str(lst.id), "company_count": lst.company_count}


@router.get("/lists")
def list_lead_lists(_: Auth, db: Session = Depends(get_db)) -> dict[str, Any]:
    rows = db.query(LeadList).order_by(LeadList.created_at.desc()).all()
    return {
        "items": [
            {
                "id": str(r.id),
                "name": r.name,
                "icp_id": str(r.icp_id) if r.icp_id else None,
                "company_count": r.company_count,
            }
            for r in rows
        ]
    }


@router.post("/lists")
def create_list(_: Auth, body: LeadListCreate, db: Session = Depends(get_db)) -> dict[str, Any]:
    lst = LeadList(name=body.name, icp_id=body.icp_id, description=body.description)
    db.add(lst)
    db.commit()
    db.refresh(lst)
    return {"id": str(lst.id)}


@router.get("/lists/{list_id}/companies")
def list_companies(
    _: Auth,
    list_id: UUID,
    status: str | None = Query(None, description="Filter by lead status (new/contacted/qualified/rejected)"),
    min_priority: int | None = Query(None, ge=0, le=100),
    industry: str | None = Query(None, description="Substring match on company industry"),
    size: str | None = Query(None, description="Exact company size tier"),
    location: str | None = Query(None, description="Substring match on location/country"),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    lst = db.get(LeadList, list_id)
    if not lst:
        raise HTTPException(404, "Lead list not found")
    items = service.list_lead_list_companies_enriched(
        db,
        list_id,
        status=status,
        min_priority=min_priority,
        industry=industry,
        size=size,
        location=location,
    )
    return {"items": items}


@router.put("/lists/{list_id}/companies/{company_id}")
def update_list_company(
    _: Auth,
    list_id: UUID,
    company_id: UUID,
    body: LeadListCompanyUpdate,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    row = db.get(LeadListCompany, (list_id, company_id))
    if not row:
        raise HTTPException(404, "Not in list")
    if body.status is not None:
        row.status = body.status
    if body.notes is not None:
        row.notes = body.notes
    db.commit()
    return {"ok": True}


@router.post("/score")
def score_company(_: Auth, body: ScoreRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        return service.compute_fit_for_company(db, body.company_id, body.icp_id)
    except ValueError as e:
        raise HTTPException(404, str(e)) from e
