"""M5 Pipeline — deals, activities, forecasting (APEX_M5)."""

from __future__ import annotations

import json
import re
import uuid
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.ai_router.router import AIRouter
from app.core.db.models.pipeline import Activity, Deal, Task

router_ai = AIRouter()

STAGE_PROBABILITY = {
    "lead": 5,
    "contacted": 15,
    "engaged": 30,
    "meeting_scheduled": 50,
    "meeting_done": 60,
    "proposal_sent": 70,
    "negotiation": 80,
    "closed_won": 100,
    "closed_lost": 0,
}

# §5.1 — stages considered "committed" (late funnel)
COMMITTED_STAGES = frozenset({"proposal_sent", "negotiation"})


def compute_deal_score(db: Session, deal: Deal) -> int:
    """
    §4.1 scoring factors (weighted):
    engagement 20%, meetings 15%, stakeholders 20%,
    timeline 15%, budget 10%, objection-handling 10%, momentum 10%.
    Each sub-factor yields 0–100; total = weighted sum clamped 0–100.
    """
    deal_id = deal.id

    meetings = db.scalar(
        select(func.count()).select_from(Activity).where(Activity.deal_id == deal_id, Activity.type == "meeting")
    ) or 0
    meeting_score = min(100, meetings * 25)

    activities_total = db.scalar(
        select(func.count()).select_from(Activity).where(Activity.deal_id == deal_id)
    ) or 0
    engagement_score = min(100, activities_total * 15)

    stakeholder_count = 0
    stakeholder_acts = (
        db.query(Activity.ai_extracted_info)
        .filter(Activity.deal_id == deal_id, Activity.ai_extracted_info.isnot(None))
        .all()
    )
    for (info,) in stakeholder_acts:
        if isinstance(info, dict):
            sh = info.get("key_stakeholders")
            if isinstance(sh, list):
                stakeholder_count = max(stakeholder_count, len(sh))
    stakeholder_score = min(100, stakeholder_count * 30)

    has_close = deal.expected_close_date is not None
    timeline_score = 60 if has_close else 20

    stage_idx = list(STAGE_PROBABILITY.keys())
    try:
        pos = stage_idx.index((deal.stage or "lead").lower())
    except ValueError:
        pos = 0
    budget_score = min(100, int(pos / max(len(stage_idx) - 1, 1) * 100))

    buying_signals = 0
    objections = 0
    for (info,) in stakeholder_acts:
        if isinstance(info, dict):
            bs = info.get("buying_signals")
            if isinstance(bs, list):
                buying_signals += len(bs)
            ob = info.get("objections")
            if isinstance(ob, list):
                objections += len(ob)
    obj_handling_score = min(100, buying_signals * 20) if objections <= buying_signals else max(0, 50 - objections * 10)

    now = datetime.now(timezone.utc)
    days_since_update = (now - (deal.updated_at or deal.created_at or now)).days
    momentum_score = max(0, 100 - days_since_update * 5)

    total = (
        0.20 * engagement_score
        + 0.15 * meeting_score
        + 0.20 * stakeholder_score
        + 0.15 * timeline_score
        + 0.10 * budget_score
        + 0.10 * max(0, min(100, obj_handling_score))
        + 0.10 * max(0, min(100, momentum_score))
    )
    return max(0, min(100, round(total)))


def _score_multiplier(deal_score: int) -> Decimal:
    if deal_score >= 80:
        return Decimal("1.2")
    if deal_score >= 60:
        return Decimal("1.0")
    if deal_score >= 40:
        return Decimal("0.7")
    return Decimal("0.4")


def _previous_notes_summary(db: Session, deal_id: uuid.UUID, limit: int = 2) -> str:
    rows = (
        db.query(Activity)
        .filter(Activity.deal_id == deal_id, Activity.type == "meeting")
        .order_by(Activity.created_at.desc())
        .limit(limit)
        .all()
    )
    parts = []
    for a in rows:
        if a.ai_summary:
            parts.append(a.ai_summary[:800])
    return "\n---\n".join(parts) if parts else "(none)"


async def process_meeting_notes(db: Session, deal_id: uuid.UUID, raw_notes: str) -> Activity:
    """§3 — Claude JSON + tasks + deal_score delta."""
    deal = db.get(Deal, deal_id)
    if not deal:
        raise ValueError("Deal not found")
    from app.core.db.models.company import Company

    comp = db.get(Company, deal.company_id) if deal.company_id else None
    prev = _previous_notes_summary(db, deal_id)

    system = """Process meeting notes and return ONLY valid JSON with keys:
summary (string, 2-3 sentences),
pain_points (array of strings), objections (array), buying_signals (array), red_flags (array),
next_steps (array of {action, due_date, owner}),
key_stakeholders (array of {name, role, influence}),
deal_score_delta (integer from -10 to 20),
recommended_next_action (string)."""
    user = f"""RAW NOTES:
{raw_notes}

DEAL CONTEXT:
Company: {comp.name if comp else "N/A"}
Stage: {deal.stage}
Previous notes summary:
{prev}
"""
    text = await router_ai.complete_text("meeting_notes", system, user, db)
    try:
        m = re.search(r"```(?:json)?\s*([\s\S]*?)```", text.strip())
        js = m.group(1).strip() if m else text.strip()
        data = json.loads(js)
    except (json.JSONDecodeError, AttributeError):
        data = {
            "summary": text[:500],
            "pain_points": [],
            "objections": [],
            "buying_signals": [],
            "red_flags": [],
            "next_steps": [],
            "key_stakeholders": [],
            "deal_score_delta": 0,
            "recommended_next_action": "",
        }

    act = Activity(
        deal_id=deal_id,
        company_id=deal.company_id,
        type="meeting",
        title="Meeting notes",
        body=raw_notes,
        ai_summary=data.get("summary"),
        ai_next_steps=data.get("next_steps"),
        ai_extracted_info={
            "pain_points": data.get("pain_points"),
            "objections": data.get("objections"),
            "buying_signals": data.get("buying_signals"),
            "red_flags": data.get("red_flags"),
            "key_stakeholders": data.get("key_stakeholders"),
            "recommended_next_action": data.get("recommended_next_action"),
        },
        completed_at=datetime.now(timezone.utc),
    )
    db.add(act)
    db.flush()
    delta = int(data.get("deal_score_delta") or 0)
    deal.deal_score = max(0, min(100, (deal.deal_score or 50) + delta))
    deal.updated_at = datetime.now(timezone.utc)
    for step in data.get("next_steps") or []:
        if isinstance(step, dict) and step.get("action"):
            due = step.get("due_date")
            d: date | None = None
            if due:
                try:
                    d = date.fromisoformat(str(due)[:10])
                except ValueError:
                    d = None
            db.add(
                Task(
                    deal_id=deal_id,
                    activity_id=act.id,
                    title=str(step["action"])[:500],
                    due_date=d,
                    priority="medium",
                    owner=str(step.get("owner") or "")[:200] or None,
                )
            )
    db.commit()
    db.refresh(act)
    return act


def forecast_metrics(db: Session) -> dict[str, Any]:
    """§5.1–5.2 core forecast + committed + best case."""
    deals = db.execute(select(Deal).where(Deal.closed_at.is_(None))).scalars().all()
    pipeline_value = Decimal("0")
    weighted = Decimal("0")
    ai_forecast = Decimal("0")
    committed_value = Decimal("0")
    for d in deals:
        v = d.value or Decimal("0")
        pipeline_value += v
        st = (d.stage or "").lower()
        if st in COMMITTED_STAGES:
            committed_value += v
        p = STAGE_PROBABILITY.get(st, d.probability or 5) / 100.0
        weighted += v * Decimal(str(p))
        mult = _score_multiplier(d.deal_score or 50)
        ai_forecast += v * Decimal(str(p)) * mult
    best_case = float(pipeline_value)
    return {
        "pipeline_value": float(pipeline_value),
        "weighted_forecast": float(weighted),
        "ai_forecast": float(ai_forecast),
        "committed_value": float(committed_value),
        "best_case": best_case,
        "open_deals": len(deals),
    }


def forecast_by_period(db: Session) -> list[dict[str, Any]]:
    """Forecast grouped by expected_close_date month."""
    deals = db.execute(select(Deal).where(Deal.closed_at.is_(None))).scalars().all()
    buckets: dict[str, dict[str, Any]] = {}
    for d in deals:
        if d.expected_close_date:
            key = d.expected_close_date.strftime("%Y-%m")
        else:
            key = "no_date"
        if key not in buckets:
            buckets[key] = {"period": key, "pipeline_value": 0.0, "weighted": 0.0, "ai_forecast": 0.0, "deals": 0}
        v = float(d.value or 0)
        st = (d.stage or "").lower()
        p = STAGE_PROBABILITY.get(st, d.probability or 5) / 100.0
        mult = float(_score_multiplier(d.deal_score or 50))
        buckets[key]["pipeline_value"] += v
        buckets[key]["weighted"] += v * p
        buckets[key]["ai_forecast"] += v * p * mult
        buckets[key]["deals"] += 1
    for b in buckets.values():
        b["pipeline_value"] = round(b["pipeline_value"], 2)
        b["weighted"] = round(b["weighted"], 2)
        b["ai_forecast"] = round(b["ai_forecast"], 2)
    return sorted(buckets.values(), key=lambda x: x["period"])


def pipeline_stats(db: Session) -> dict[str, Any]:
    """§5.2 + §7 stats — win rate, cycle, conversion."""
    now = datetime.now(timezone.utc)
    since_30 = now - timedelta(days=30)

    closed_recent = (
        db.query(Deal)
        .filter(Deal.closed_at.isnot(None), Deal.closed_at >= since_30)
        .all()
    )
    won_r = [d for d in closed_recent if (d.stage or "").lower() == "closed_won"]
    lost_r = [d for d in closed_recent if (d.stage or "").lower() == "closed_lost"]
    denom = len(won_r) + len(lost_r)
    win_rate_30d = round(len(won_r) / denom, 4) if denom else None

    won_all = [d for d in db.query(Deal).all() if (d.stage or "").lower() == "closed_won" and d.closed_at]
    cycles: list[int] = []
    sizes: list[float] = []
    for d in won_all:
        if d.closed_at and d.created_at:
            cycles.append(max(0, (d.closed_at - d.created_at).days))
        if d.value:
            sizes.append(float(d.value))
    avg_cycle = round(sum(cycles) / len(cycles), 1) if cycles else None
    avg_won_size = round(sum(sizes) / len(sizes), 2) if sizes else None

    open_deals = db.execute(select(Deal).where(Deal.closed_at.is_(None))).scalars().all()
    by_stage: dict[str, int] = defaultdict(int)
    for d in open_deals:
        by_stage[(d.stage or "unknown").lower()] += 1
    total_open = len(open_deals)
    conversion_open = {k: {"count": v, "pct": round(v / total_open, 4) if total_open else 0} for k, v in sorted(by_stage.items())}

    return {
        "win_rate_30d": win_rate_30d,
        "closed_won_30d": len(won_r),
        "closed_lost_30d": len(lost_r),
        "avg_deal_cycle_days": avg_cycle,
        "avg_won_deal_size": avg_won_size,
        "open_deals_by_stage": conversion_open,
    }


def apply_stage_change(deal: Deal, new_stage: str) -> None:
    deal.stage = new_stage
    deal.probability = STAGE_PROBABILITY.get(new_stage.lower(), deal.probability)
    ns = new_stage.lower()
    if ns in ("closed_won", "closed_lost"):
        deal.closed_at = datetime.now(timezone.utc)
    else:
        deal.closed_at = None
    deal.updated_at = datetime.now(timezone.utc)


def deal_to_dict(d: Deal) -> dict[str, Any]:
    return {
        "id": str(d.id),
        "name": d.name,
        "company_id": str(d.company_id) if d.company_id else None,
        "stage": d.stage,
        "value": float(d.value) if d.value else None,
        "currency": d.currency,
        "probability": d.probability,
        "deal_score": d.deal_score,
        "expected_close_date": d.expected_close_date.isoformat() if d.expected_close_date else None,
        "owner": d.owner,
        "source": d.source,
        "lost_reason": d.lost_reason,
        "created_at": d.created_at.isoformat() if d.created_at else None,
        "updated_at": d.updated_at.isoformat() if d.updated_at else None,
        "closed_at": d.closed_at.isoformat() if d.closed_at else None,
    }


def list_deals_filtered(
    db: Session,
    *,
    stage: str | None = None,
    min_deal_score: int | None = None,
    max_deal_score: int | None = None,
) -> list[dict[str, Any]]:
    q = db.query(Deal)
    if stage:
        q = q.filter(func.lower(Deal.stage) == stage.lower())
    if min_deal_score is not None:
        q = q.filter(Deal.deal_score >= min_deal_score)
    if max_deal_score is not None:
        q = q.filter(Deal.deal_score <= max_deal_score)
    rows = q.order_by(Deal.updated_at.desc()).all()
    return [deal_to_dict(r) for r in rows]


def get_deal_detail(db: Session, deal_id: uuid.UUID) -> dict[str, Any] | None:
    d = db.get(Deal, deal_id)
    if not d:
        return None
    last_act = (
        db.query(Activity)
        .filter(Activity.deal_id == deal_id)
        .order_by(Activity.created_at.desc())
        .first()
    )
    out = deal_to_dict(d)
    out["last_activity_at"] = last_act.created_at.isoformat() if last_act else None
    return out


def list_pending_tasks(db: Session) -> list[dict[str, Any]]:
    """§7 — pending tasks due today or overdue (UTC date)."""
    today = datetime.now(timezone.utc).date()
    rows = (
        db.query(Task)
        .filter(Task.status == "pending")
        .filter((Task.due_date.is_(None)) | (Task.due_date <= today))
        .order_by(Task.due_date.asc().nulls_last(), Task.created_at.asc())
        .all()
    )
    out = []
    for t in rows:
        d = db.get(Deal, t.deal_id) if t.deal_id else None
        out.append(
            {
                "id": str(t.id),
                "deal_id": str(t.deal_id) if t.deal_id else None,
                "deal_name": d.name if d else None,
                "title": t.title,
                "due_date": t.due_date.isoformat() if t.due_date else None,
                "priority": t.priority,
                "owner": t.owner,
                "overdue": bool(t.due_date and t.due_date < today),
            }
        )
    return out


def mark_task_done(db: Session, task_id: uuid.UUID) -> bool:
    t = db.get(Task, task_id)
    if not t:
        return False
    t.status = "done"
    db.commit()
    return True


def activity_to_item(a: Activity) -> dict[str, Any]:
    return {
        "id": str(a.id),
        "type": a.type,
        "title": a.title,
        "body": (a.body or "")[:2000],
        "ai_summary": a.ai_summary,
        "ai_next_steps": a.ai_next_steps,
        "ai_extracted_info": a.ai_extracted_info,
        "scheduled_at": a.scheduled_at.isoformat() if a.scheduled_at else None,
        "completed_at": a.completed_at.isoformat() if a.completed_at else None,
        "created_at": a.created_at.isoformat() if a.created_at else None,
    }
