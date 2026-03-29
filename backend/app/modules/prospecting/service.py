"""M2 Prospecting — ICP, search, lead lists."""

from __future__ import annotations

import asyncio
import json
import logging
import re
import uuid
from typing import Any

from sqlalchemy import and_, desc, select
from sqlalchemy.orm import Session

from app.core.ai_router.router import AIRouter
from app.core.db.models.company import Company
from app.core.db.models.intelligence import CompanyIntelligence
from app.core.db.models.prospecting import ICPProfile, LeadList, LeadListCompany
from app.core.db.session import SessionLocal
from app.modules.intelligence import service as intel_service
from app.modules.prospecting.scoring import calculate_fit_score, priority_score

log = logging.getLogger(__name__)
router_ai = AIRouter()


def _extract_json(text: str) -> dict[str, Any]:
    text = text.strip()
    m = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    if m:
        text = m.group(1).strip()
    return json.loads(text)


def company_context_for_fit(db: Session, company_id: uuid.UUID) -> dict[str, Any]:
    """Build §3.1 scoring input from Company + latest intelligence."""
    comp = db.get(Company, company_id)
    if not comp:
        return {}
    intel = intel_service.get_latest_intelligence(db, company_id)
    triggers: list = []
    funding_stage: str | None = None
    if intel:
        tr = intel.get("triggers")
        triggers = tr if isinstance(tr, list) else []
        fi = intel.get("funding_info")
        if isinstance(fi, dict):
            raw = fi.get("stage") or fi.get("round")
            funding_stage = str(raw) if raw is not None else None
    return {
        "industry": comp.industry,
        "size": comp.size,
        "country": comp.country,
        "location": comp.location,
        "description": comp.description,
        "triggers": [t for t in triggers if isinstance(t, dict)],
        "funding_stage": funding_stage,
    }


async def build_icp_from_text(db: Session, name: str, text: str, created_from: str) -> ICPProfile:
    system = """You output only valid JSON for an ICP profile with keys:
industries (list of strings), company_sizes (list: startup|smb|mid-market|enterprise),
employee_range {min, max}, locations (list), likely_tech_stack (list), funding_stages (list),
growth_signals (list), pain_points (list), decision_makers (list), exclude_if (list)."""
    user = f"Product / context:\n{text}"
    raw = await router_ai.complete_text("icp_building", system, user, db)
    try:
        params = _extract_json(raw)
    except json.JSONDecodeError:
        params = {
            "industries": [],
            "company_sizes": ["smb", "mid-market"],
            "employee_range": {"min": 10, "max": 500},
            "locations": [],
            "likely_tech_stack": [],
            "funding_stages": [],
            "growth_signals": [],
            "pain_points": [],
            "decision_makers": [],
            "exclude_if": [],
        }
    icp = ICPProfile(
        name=name,
        description=text[:2000],
        parameters=params,
        created_from=created_from,
    )
    db.add(icp)
    db.commit()
    db.refresh(icp)
    return icp


def create_icp_manual(
    db: Session,
    name: str,
    parameters: dict[str, Any],
    *,
    description: str | None,
    created_from: str,
) -> ICPProfile:
    icp = ICPProfile(
        name=name,
        description=description,
        parameters=parameters,
        created_from=created_from,
    )
    db.add(icp)
    db.commit()
    db.refresh(icp)
    return icp


async def _analyze_company_id(company_id: uuid.UUID) -> None:
    session = SessionLocal()
    try:
        c = session.get(Company, company_id)
        if c:
            await intel_service.run_analyze(session, c.name, c.domain, skip_cache=False)
    except Exception:
        log.exception("M1 bulk intelligence failed for company_id=%s", company_id)
    finally:
        session.close()


async def search_companies_by_icp(
    db: Session,
    icp_id: uuid.UUID,
    limit: int,
    existing_list_id: uuid.UUID | None = None,
) -> LeadList:
    icp = db.get(ICPProfile, icp_id)
    if not icp:
        raise ValueError("ICP not found")
    params = icp.parameters or {}

    # §4.1 search prompt template
    industries = params.get("industries") or []
    sizes = params.get("company_sizes") or []
    er = params.get("employee_range") or {}
    locs = params.get("locations") or []
    fund = params.get("funding_stages") or []
    pains = params.get("pain_points") or []
    prompt = f"""Find companies matching this profile:
- Industry: {industries}
- Size: {sizes} ({er.get("min", "?")}-{er.get("max", "?")} employees)
- Location: {locs}
- Growth stage: {fund}
- Pain points they likely have: {pains}

Find {limit} specific real B2B companies with name and domain.
Return a JSON array of objects with keys: name, domain (string or null).
Only JSON array, no markdown."""

    text = await router_ai.research_prompt("company_research", prompt, db)
    try:
        arr = _extract_json(text)
        if isinstance(arr, dict) and "companies" in arr:
            arr = arr["companies"]
        if not isinstance(arr, list):
            arr = []
    except json.JSONDecodeError:
        arr = []

    if not arr:
        if existing_list_id:
            lst = db.get(LeadList, existing_list_id)
            if not lst:
                raise ValueError("Lead list not found")
            lead_list_id = lst.id
        else:
            lst = LeadList(name=f"Search {icp.name}", icp_id=icp_id)
            db.add(lst)
            db.flush()
            lead_list_id = lst.id
        lst = db.get(LeadList, lead_list_id)
        assert lst
        lst.company_count = 0
        db.commit()
        db.refresh(lst)
        return lst

    if existing_list_id:
        lst = db.get(LeadList, existing_list_id)
        if not lst:
            raise ValueError("Lead list not found")
        lead_list_id = lst.id
    else:
        lst = LeadList(name=f"Search {icp.name}", icp_id=icp_id)
        db.add(lst)
        db.flush()
        lead_list_id = lst.id

    company_ids: list[uuid.UUID] = []
    for item in arr[:limit]:
        name = (item.get("name") or "").strip() or "Unknown"
        domain = (item.get("domain") or "").strip() or None
        if domain:
            domain = domain.replace("www.", "").split("/")[0].lower()

        existing = None
        if domain:
            existing = db.execute(select(Company).where(Company.domain == domain)).scalar_one_or_none()
        if not existing:
            existing = db.execute(select(Company).where(Company.name == name)).scalar_one_or_none()
        if not existing:
            existing = Company(name=name, domain=domain, source="prospecting")
            db.add(existing)
            db.flush()

        company_ids.append(existing.id)

    db.commit()

    # §4.2: parallel M1 intelligence (separate DB session per task)
    await asyncio.gather(*[_analyze_company_id(cid) for cid in company_ids])

    count = 0
    for cid in company_ids:
        existing = db.get(Company, cid)
        if not existing:
            continue
        db.refresh(existing)
        ctx = company_context_for_fit(db, existing.id)
        intel = intel_service.get_latest_intelligence(db, existing.id)
        contact = intel["contact_score"] if intel else existing.contact_score or 0
        fit = calculate_fit_score(ctx, params)
        pri = priority_score(fit, contact)
        existing.icp_fit_score = fit
        existing.contact_score = contact

        link = db.execute(
            select(LeadListCompany).where(
                and_(
                    LeadListCompany.list_id == lead_list_id,
                    LeadListCompany.company_id == existing.id,
                )
            )
        ).scalar_one_or_none()
        if not link:
            db.add(
                LeadListCompany(
                    list_id=lead_list_id,
                    company_id=existing.id,
                    fit_score=fit,
                    contact_score=contact,
                    priority_score=pri,
                )
            )
        else:
            link.fit_score = fit
            link.contact_score = contact
            link.priority_score = pri
        count += 1

    lst = db.get(LeadList, lead_list_id)
    assert lst
    lst.company_count = count
    db.commit()
    db.refresh(lst)
    return lst


def compute_fit_for_company(db: Session, company_id: uuid.UUID, icp_id: uuid.UUID) -> dict[str, int]:
    comp = db.get(Company, company_id)
    icp = db.get(ICPProfile, icp_id)
    if not comp or not icp:
        raise ValueError("Not found")
    ctx = company_context_for_fit(db, company_id)
    intel = intel_service.get_latest_intelligence(db, company_id)
    contact = intel["contact_score"] if intel else comp.contact_score or 0
    fit = calculate_fit_score(ctx, icp.parameters or {})
    pri = priority_score(fit, contact)
    return {"fit_score": fit, "contact_score": contact, "priority_score": pri}


def last_trigger_from_intel(intel_row: CompanyIntelligence | None) -> tuple[str | None, str | None]:
    if not intel_row or not intel_row.triggers:
        return None, None
    triggers = [t for t in intel_row.triggers if isinstance(t, dict)]
    if not triggers:
        return None, None
    sorted_t = sorted(triggers, key=lambda x: str(x.get("date") or ""), reverse=True)
    t = sorted_t[0]
    return (t.get("title"), t.get("date"))


def list_lead_list_companies_enriched(
    db: Session,
    list_id: uuid.UUID,
    *,
    status: str | None = None,
    min_priority: int | None = None,
    industry: str | None = None,
    size: str | None = None,
    location: str | None = None,
) -> list[dict[str, Any]]:
    q = db.query(LeadListCompany).filter(LeadListCompany.list_id == list_id)
    if status:
        q = q.filter(LeadListCompany.status == status)
    rows = q.all()
    company_ids = [r.company_id for r in rows]
    if not company_ids:
        return []

    intels = (
        db.query(CompanyIntelligence)
        .filter(CompanyIntelligence.company_id.in_(company_ids))
        .order_by(desc(CompanyIntelligence.created_at))
        .all()
    )
    latest_intel: dict[uuid.UUID, CompanyIntelligence] = {}
    for intel in intels:
        if intel.company_id not in latest_intel:
            latest_intel[intel.company_id] = intel

    items: list[dict[str, Any]] = []
    for r in rows:
        c = db.get(Company, r.company_id)
        if not c:
            continue
        intel = latest_intel.get(c.id)
        lt, ld = last_trigger_from_intel(intel)
        item = {
            "company_id": str(c.id),
            "name": c.name,
            "domain": c.domain,
            "industry": c.industry,
            "size": c.size,
            "location": c.location,
            "country": c.country,
            "fit_score": r.fit_score,
            "contact_score": r.contact_score,
            "priority_score": r.priority_score,
            "status": r.status,
            "notes": r.notes,
            "last_trigger_title": lt,
            "last_trigger_date": ld,
            "trigger_count": len(intel.triggers) if intel and intel.triggers else 0,
        }
        items.append(item)

    items.sort(key=lambda x: (x["priority_score"] or 0), reverse=True)
    if min_priority is not None:
        items = [x for x in items if (x["priority_score"] or 0) >= min_priority]
    if industry:
        ind_low = industry.lower()
        items = [x for x in items if ind_low in (x.get("industry") or "").lower()]
    if size:
        sz_low = size.lower()
        items = [x for x in items if (x.get("size") or "").lower() == sz_low]
    if location:
        loc_low = location.lower()
        items = [
            x for x in items
            if loc_low in (x.get("location") or "").lower() or loc_low in (x.get("country") or "").lower()
        ]
    return items
