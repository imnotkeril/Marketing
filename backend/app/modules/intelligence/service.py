"""M1 Intelligence — company research and trigger analysis."""

from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.core.ai_router.router import AIRouter
from app.core.cache import get_cached_intelligence, set_cached_intelligence
from app.core.db.models.company import Company
from app.core.db.models.intelligence import CompanyIntelligence
from app.core.event_bus import publish
from app.modules.intelligence.scoring import calculate_contact_score

router = AIRouter()

_WEIGHT_ORDER = {"high": 0, "medium": 1, "low": 2}


def _sort_triggers(triggers: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """TZ §7: by weight then recency."""

    def sort_key(t: dict[str, Any]) -> tuple[int, str]:
        w = str(t.get("weight", "low")).lower()
        return (_WEIGHT_ORDER.get(w, 3), str(t.get("date") or ""))

    return sorted(triggers, key=sort_key)


def _extract_json(text: str) -> dict[str, Any]:
    text = text.strip()
    m = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    if m:
        text = m.group(1).strip()
    return json.loads(text)


async def run_analyze(
    db: Session,
    company_name: str,
    domain: str | None,
    *,
    skip_cache: bool = False,
) -> dict[str, Any]:
    if not skip_cache:
        cached = get_cached_intelligence(company_name, domain)
        if cached:
            cached["cached"] = True
            tr = cached.get("triggers")
            if isinstance(tr, list):
                cached["triggers"] = _sort_triggers([t for t in tr if isinstance(t, dict)])
            return cached

    research_prompt = f"""Research the company "{company_name}"{f' (domain: {domain})' if domain else ''}.
Summarize: industry, approximate size, recent news (last 90 days), funding if any, hiring signals, product updates.
Be concise bullet points."""

    raw_research = await router.research_prompt("company_research", research_prompt, db)

    social_raw: dict[str, Any] | None = None
    try:
        social_text = await router.research_prompt(
            "social_monitoring",
            f"Recent public social mentions for company {company_name} {domain or ''} — bullet list, last 30 days.",
            db,
        )
        social_raw = {"text": social_text}
    except Exception:
        social_raw = None

    structure_system = """You are an intelligence analyst. Output a single JSON object only, no markdown.
Keys:
- industry (string), sub_industry (string or null), size (one of: startup, smb, mid-market, enterprise), employee_count (int or null),
  location (string or null), country (string or null), linkedin_url (string or null), twitter_handle (string or null),
  description (string), founded_year (int or null)
- recent_news: array of {title, date, url, summary}
- funding_info: object {stage, amount, date, investors} or empty object
- key_people: array of {name, title, linkedin, recent_post}
- hiring_signals: array of {role, count, date}
- product_updates: array of {name, date, description}
- social_mentions: array of {platform, author, text, date, sentiment}
- triggers: array of {type, title, date, weight, source} where weight is high|medium|low
- trigger_summary (string), recommended_angle (string), contact_score_reason (string)
Use the research text provided."""

    structure_user = f"RESEARCH:\n{raw_research}\n\nSOCIAL:\n{social_raw or 'N/A'}"

    analyzed = await router.complete_text(
        "text_generation",
        structure_system,
        structure_user,
        db,
    )
    try:
        data = _extract_json(analyzed)
    except json.JSONDecodeError:
        data = {
            "industry": None,
            "description": analyzed[:2000],
            "triggers": [],
            "recent_news": [],
            "key_people": [],
            "funding_info": {},
            "social_mentions": [],
            "trigger_summary": "",
            "recommended_angle": "",
            "contact_score_reason": "",
        }

    triggers = data.get("triggers") or []
    if not isinstance(triggers, list):
        triggers = []
    triggers = _sort_triggers([t for t in triggers if isinstance(t, dict)])

    days_since: int | None = None
    if domain:
        existing = db.execute(select(Company).where(Company.domain == domain)).scalar_one_or_none()
    else:
        existing = db.execute(select(Company).where(Company.name == company_name)).scalar_one_or_none()
    if existing and existing.last_enriched_at:
        days_since = max(0, (datetime.now(timezone.utc) - existing.last_enriched_at).days)
    contact_score = calculate_contact_score(triggers, days_since_last_contact=days_since)

    comp = existing
    if not comp:
        comp = Company(
            name=company_name,
            domain=domain,
            industry=data.get("industry"),
            sub_industry=data.get("sub_industry"),
            size=data.get("size"),
            employee_count=data.get("employee_count"),
            location=data.get("location"),
            country=data.get("country"),
            linkedin_url=data.get("linkedin_url"),
            twitter_handle=data.get("twitter_handle"),
            description=data.get("description"),
            founded_year=data.get("founded_year"),
            contact_score=contact_score,
            source="manual",
        )
        db.add(comp)
        db.flush()
    else:
        comp.industry = data.get("industry") or comp.industry
        comp.contact_score = contact_score
        comp.last_enriched_at = datetime.now(timezone.utc)

    intel = CompanyIntelligence(
        company_id=comp.id,
        raw_perplexity_data={"text": raw_research[:50000]},
        raw_grok_data=social_raw,
        recent_news=data.get("recent_news"),
        funding_info=data.get("funding_info") or {},
        key_people=data.get("key_people"),
        hiring_signals=data.get("hiring_signals"),
        product_updates=data.get("product_updates"),
        social_mentions=data.get("social_mentions"),
        triggers=triggers,
        trigger_summary=data.get("trigger_summary"),
        contact_score=contact_score,
        contact_score_reason=data.get("contact_score_reason"),
        recommended_angle=data.get("recommended_angle"),
        expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
    )
    db.add(intel)
    db.commit()
    db.refresh(comp)
    db.refresh(intel)

    for t in triggers:
        if str(t.get("weight", "")).lower() == "high":
            await publish(
                "trigger.high_priority",
                {"company_id": str(comp.id), "trigger": t},
            )
            break

    out = {
        "company": {
            "id": str(comp.id),
            "name": comp.name,
            "domain": comp.domain,
            "industry": comp.industry,
            "size": comp.size,
            "location": comp.location,
            "country": comp.country,
            "linkedin_url": comp.linkedin_url,
            "twitter_handle": comp.twitter_handle,
            "description": comp.description,
        },
        "contact_score": contact_score,
        "contact_score_reason": intel.contact_score_reason,
        "recommended_angle": intel.recommended_angle,
        "trigger_summary": intel.trigger_summary,
        "triggers": triggers,
        "key_people": data.get("key_people") or [],
        "recent_news": data.get("recent_news") or [],
        "funding_info": data.get("funding_info"),
        "social_mentions": data.get("social_mentions") or [],
        "cached": False,
        "generated_at": intel.created_at.isoformat(),
        "intelligence_id": str(intel.id),
    }
    set_cached_intelligence(company_name, domain, out)
    return out


def get_latest_intelligence(db: Session, company_id: uuid.UUID) -> dict[str, Any] | None:
    comp = db.get(Company, company_id)
    if not comp:
        return None
    intel = db.execute(
        select(CompanyIntelligence)
        .where(CompanyIntelligence.company_id == company_id)
        .order_by(desc(CompanyIntelligence.created_at))
        .limit(1)
    ).scalar_one_or_none()
    if not intel:
        return None
    raw_triggers = intel.triggers or []
    triggers = _sort_triggers([t for t in raw_triggers if isinstance(t, dict)])
    return {
        "company": {
            "id": str(comp.id),
            "name": comp.name,
            "domain": comp.domain,
            "industry": comp.industry,
            "size": comp.size,
            "location": comp.location,
            "country": comp.country,
            "linkedin_url": comp.linkedin_url,
            "twitter_handle": comp.twitter_handle,
            "description": comp.description,
        },
        "contact_score": intel.contact_score,
        "contact_score_reason": intel.contact_score_reason,
        "recommended_angle": intel.recommended_angle,
        "trigger_summary": intel.trigger_summary,
        "triggers": triggers,
        "key_people": intel.key_people or [],
        "recent_news": intel.recent_news or [],
        "funding_info": intel.funding_info,
        "social_mentions": intel.social_mentions or [],
        "cached": False,
        "generated_at": intel.created_at.isoformat(),
        "intelligence_id": str(intel.id),
    }


def trending_companies(db: Session, hours: int = 24) -> list[dict[str, Any]]:
    """TZ §6: companies with new triggers in the window (non-empty triggers JSON array)."""
    since = datetime.now(timezone.utc) - timedelta(hours=hours)
    rows = db.execute(
        select(CompanyIntelligence, Company)
        .join(Company, Company.id == CompanyIntelligence.company_id)
        .where(
            CompanyIntelligence.created_at >= since,
            func.jsonb_array_length(CompanyIntelligence.triggers) > 0,
        )
        .order_by(desc(CompanyIntelligence.contact_score))
        .limit(50)
    ).all()
    result = []
    for intel, comp in rows:
        result.append(
            {
                "company_id": str(comp.id),
                "name": comp.name,
                "contact_score": intel.contact_score,
                "created_at": intel.created_at.isoformat(),
            }
        )
    return result
