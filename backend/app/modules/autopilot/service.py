"""M6 autopilot — tasks, decisions, Pinecone optional."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db.models.autopilot import (
    AutopilotConfig,
    AutopilotDecision,
    AutopilotTask,
    PerformanceSnapshot,
)
from app.modules.intelligence import service as intel_service
from app.modules.outreach import service as outreach_service
from app.modules.pipeline import service as pipeline_service


def get_or_create_config(db: Session) -> AutopilotConfig:
    row = db.query(AutopilotConfig).first()
    if not row:
        row = AutopilotConfig(name="default", is_active=False)
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


def pinecone_upsert_stub(text: str, metadata: dict) -> None:
    """Hook for Pinecone — wire embeddings + index dimension in production."""
    _ = (text, metadata, get_settings().pinecone_api_key)


def create_task(db: Session, task_type: str, payload: dict | None, approval_required: bool = True) -> AutopilotTask:
    t = AutopilotTask(
        task_type=task_type,
        payload=payload,
        approval_required=approval_required,
        status="pending",
    )
    db.add(t)
    db.commit()
    db.refresh(t)
    return t


def approve_task(db: Session, task_id: uuid.UUID) -> AutopilotTask | None:
    t = db.get(AutopilotTask, task_id)
    if not t:
        return None
    t.status = "approved"
    t.approved_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(t)
    return t


def collect_state(db: Session) -> dict[str, Any]:
    """Aggregate live metrics from M1–M5 for the daily orchestration cycle."""
    forecast = pipeline_service.forecast_metrics(db)
    pstats = pipeline_service.pipeline_stats(db)
    outreach = outreach_service.outreach_stats(db)
    trending = intel_service.trending_companies(db, hours=24)
    pending_msgs = len(outreach_service.pending_today(db))
    pending_tasks = (
        db.query(AutopilotTask)
        .filter(AutopilotTask.status.in_(("pending", "running")))
        .count()
    )
    return {
        "open_deals": forecast.get("open_deals"),
        "pipeline_value_usd": forecast.get("pipeline_value"),
        "weighted_forecast_usd": forecast.get("weighted_forecast"),
        "committed_value_usd": forecast.get("committed_value"),
        "win_rate_30d": pstats.get("win_rate_30d"),
        "trending_companies_24h": len(trending),
        "outreach_reply_rate": outreach.get("reply_rate"),
        "outreach_sent": outreach.get("sent"),
        "outreach_replied": outreach.get("replied"),
        "outreach_pending_queue": pending_msgs,
        "autopilot_pending_tasks": pending_tasks,
    }


def log_decision(
    db: Session,
    decision_type: str,
    explanation: str,
    context: dict | None,
    *,
    agent: str | None = None,
    action: str | None = None,
    data_used: list[Any] | None = None,
    alternatives: list[Any] | None = None,
    confidence: int | None = None,
    requires_approval: bool = False,
) -> AutopilotDecision:
    ctx: dict[str, Any] = dict(context or {})
    if agent:
        ctx["agent"] = agent
    if action:
        ctx["action"] = action
    if data_used is not None:
        ctx["data_used"] = data_used
    if alternatives is not None:
        ctx["alternatives"] = alternatives
    if confidence is not None:
        ctx["confidence"] = confidence
    if requires_approval:
        ctx["requires_approval"] = True
        ctx["approval_status"] = "pending"
    d = AutopilotDecision(decision_type=decision_type, explanation=explanation, context=ctx or None)
    db.add(d)
    db.commit()
    db.refresh(d)
    return d


def list_decisions(db: Session, limit: int = 100) -> list[AutopilotDecision]:
    return (
        db.query(AutopilotDecision)
        .order_by(AutopilotDecision.created_at.desc())
        .limit(min(limit, 500))
        .all()
    )


def decision_to_api(d: AutopilotDecision) -> dict[str, Any]:
    ctx = d.context or {}
    return {
        "id": str(d.id),
        "decision_type": d.decision_type,
        "explanation": d.explanation,
        "agent": ctx.get("agent"),
        "action": ctx.get("action"),
        "reasoning": d.explanation,
        "data_used": ctx.get("data_used"),
        "alternatives": ctx.get("alternatives"),
        "confidence": ctx.get("confidence"),
        "requires_approval": bool(ctx.get("requires_approval")),
        "approval_status": ctx.get("approval_status"),
        "approved_at": ctx.get("approved_at"),
        "approved_by": ctx.get("approved_by"),
        "outcome": ctx.get("outcome"),
        "created_at": d.created_at.isoformat() if d.created_at else None,
        "context": ctx,
    }


def approve_decision(db: Session, decision_id: uuid.UUID) -> AutopilotDecision | None:
    d = db.get(AutopilotDecision, decision_id)
    if not d:
        return None
    ctx = dict(d.context or {})
    if not ctx.get("requires_approval"):
        return None
    if ctx.get("approval_status") not in (None, "pending"):
        return None
    ctx["approval_status"] = "approved"
    ctx["approved_at"] = datetime.now(timezone.utc).isoformat()
    ctx["approved_by"] = "user"
    d.context = ctx
    db.commit()
    db.refresh(d)
    return d


def reject_decision(db: Session, decision_id: uuid.UUID) -> AutopilotDecision | None:
    d = db.get(AutopilotDecision, decision_id)
    if not d:
        return None
    ctx = dict(d.context or {})
    if not ctx.get("requires_approval"):
        return None
    if ctx.get("approval_status") not in (None, "pending"):
        return None
    ctx["approval_status"] = "rejected"
    ctx["rejected_at"] = datetime.now(timezone.utc).isoformat()
    d.context = ctx
    db.commit()
    db.refresh(d)
    return d


def aggregate_performance(db: Session) -> dict[str, Any]:
    """§12 performance — consolidated KPI from pipeline + outreach + intelligence."""
    f = pipeline_service.forecast_metrics(db)
    ps = pipeline_service.pipeline_stats(db)
    os_ = outreach_service.outreach_stats(db)
    trending_n = len(intel_service.trending_companies(db, hours=168))
    goals = get_or_create_config(db).goals or {}
    monthly_goal = goals.get("monthly_pipeline_usd") or goals.get("monthly_pipeline_goal")
    pipeline_val = float(f.get("pipeline_value") or 0)
    coverage = None
    if monthly_goal and float(monthly_goal) > 0:
        coverage = round(pipeline_val / float(monthly_goal), 3)
    return {
        "pipeline": {
            "value_usd": f.get("pipeline_value"),
            "weighted_forecast_usd": f.get("weighted_forecast"),
            "committed_value_usd": f.get("committed_value"),
            "open_deals": f.get("open_deals"),
            "coverage_vs_goal": coverage,
        },
        "sales": {
            "win_rate_30d": ps.get("win_rate_30d"),
            "avg_deal_cycle_days": ps.get("avg_deal_cycle_days"),
            "avg_won_deal_size": ps.get("avg_won_deal_size"),
        },
        "outreach": {
            "sent": os_.get("sent"),
            "replied": os_.get("replied"),
            "reply_rate": os_.get("reply_rate"),
            "messages_total": os_.get("messages_total"),
        },
        "intelligence": {
            "trending_companies_7d": trending_n,
        },
    }


def persist_performance_snapshot(db: Session, metrics: dict[str, Any], period: str = "daily") -> PerformanceSnapshot:
    snap = PerformanceSnapshot(period=period, metrics=metrics)
    db.add(snap)
    db.commit()
    db.refresh(snap)
    return snap


def build_weekly_report_markdown(db: Session) -> str:
    """Stub weekly report — structured summary from live aggregates (Claude hook optional)."""
    perf = aggregate_performance(db)
    decisions = list_decisions(db, limit=20)
    pv = perf["pipeline"].get("value_usd")
    pv_line = f"- Pipeline value: ${float(pv):,.0f}" if pv is not None else "- Pipeline: n/a"
    lines = [
        "## APEX AUTO-PILOT — Weekly report",
        "",
        "### Snapshot",
        pv_line,
        f"- Open deals: {perf['pipeline'].get('open_deals', 0)}",
        f"- Outreach reply rate: {perf['outreach'].get('reply_rate') or 'n/a'}",
        f"- Win rate (30d): {perf['sales'].get('win_rate_30d') or 'n/a'}",
        "",
        "### Recent decisions",
    ]
    for d in decisions[:8]:
        lines.append(f"- [{d.created_at}] {d.decision_type}: {(d.explanation or '')[:120]}")
    lines.extend(
        [
            "",
            "### Next steps",
            "- Run daily cycle while Auto-Pilot is active",
            "- Review pending approvals in Control Center",
        ]
    )
    return "\n".join(lines)


SAFETY_HARD_LIMITS = {
    "max_emails_per_hour": 100,
    "max_outreach_per_day": 50,
    "max_posts_per_day": 5,
    "cac_pause_threshold": 500,
}

BREAKER_THRESHOLDS = {
    "email_bounce_rate": 0.08,
    "outreach_spam_flag": 1,
    "budget_used_pct": 0.80,
    "reply_rate_drop_pct": 0.50,
}


def safety_check(db: Session, action_type: str, count: int = 1) -> dict[str, Any]:
    """
    §6.3 Budget Safety Rails — check hard limits before action.
    Returns {"allowed": True/False, "reason": str | None}.
    """
    cfg = get_or_create_config(db)
    cons = cfg.constraints or {}
    limits = {**SAFETY_HARD_LIMITS}
    for k, v in cons.items():
        if k.startswith("max_") or k.endswith("_threshold"):
            limits[k] = v

    if action_type == "email_send":
        limit = limits.get("max_emails_per_hour", 100)
        if count > limit:
            return {"allowed": False, "reason": f"Would exceed email hourly limit ({limit})"}
        stats = outreach_service.outreach_stats(db)
        br = stats.get("bounce_rate")
        if br is not None and br > BREAKER_THRESHOLDS["email_bounce_rate"]:
            _trip_breaker(db, "outreach", "High bounce rate", br)
            return {"allowed": False, "reason": f"Bounce rate {br:.2%} exceeds threshold"}

    if action_type == "outreach":
        limit = limits.get("max_outreach_per_day", 50)
        if count > limit:
            return {"allowed": False, "reason": f"Would exceed daily outreach limit ({limit})"}

    return {"allowed": True, "reason": None}


def evaluate_circuit_breakers(db: Session) -> list[dict[str, Any]]:
    """
    §6.5 — evaluate all breakers against current metrics.
    Auto-trips breakers when thresholds exceeded. Returns list of tripped breakers.
    """
    tripped: list[dict[str, Any]] = []
    stats = outreach_service.outreach_stats(db)

    br = stats.get("bounce_rate")
    if br is not None and br > BREAKER_THRESHOLDS["email_bounce_rate"]:
        _trip_breaker(db, "outreach", f"Bounce rate {br:.2%} > {BREAKER_THRESHOLDS['email_bounce_rate']:.0%}", br)
        tripped.append({"agent": "outreach", "metric": "bounce_rate", "value": br})

    reply_rate = stats.get("reply_rate")
    if reply_rate is not None and reply_rate < 0.01 and (stats.get("sent") or 0) > 20:
        _trip_breaker(db, "outreach", f"Reply rate critically low ({reply_rate:.2%})", reply_rate)
        tripped.append({"agent": "outreach", "metric": "reply_rate", "value": reply_rate})

    return tripped


def _trip_breaker(db: Session, agent: str, reason: str, value: Any) -> None:
    """Set a circuit breaker flag for an agent."""
    cfg = get_or_create_config(db)
    cons = dict(cfg.constraints or {})
    breakers = dict(cons.get("circuit_breakers") or {})
    if agent in breakers:
        return
    breakers[agent] = {
        "reason": reason,
        "value": value,
        "tripped_at": datetime.now(timezone.utc).isoformat(),
    }
    cons["circuit_breakers"] = breakers
    paused = list(set(cons.get("circuit_breaker_paused_agents") or []) | {agent})
    cons["circuit_breaker_paused_agents"] = paused
    cfg.constraints = cons
    db.commit()

    log_decision(
        db,
        "circuit_breaker_tripped",
        f"Auto-paused {agent}: {reason}",
        {"agent": agent, "value": value},
        agent="SafetyRails",
        action=f"pause_{agent}",
        confidence=95,
        requires_approval=True,
    )


def circuit_breaker_reset(db: Session) -> dict[str, Any]:
    c = get_or_create_config(db)
    cons = dict(c.constraints or {})
    cons["circuit_breakers"] = {}
    cons["circuit_breaker_paused_agents"] = []
    c.constraints = cons
    db.commit()
    return {"ok": True, "reset_at": datetime.now(timezone.utc).isoformat()}


def agent_status_payload(db: Session) -> dict[str, Any]:
    """§12 status — heuristic agent lights from config + data availability."""
    cfg = get_or_create_config(db)
    cons = cfg.constraints or {}
    breakers = cons.get("circuit_breakers") or {}
    active = bool(cfg.is_active)

    def light(agent_key: str, default: str = "idle") -> str:
        if breakers.get(agent_key):
            return "paused"
        if not active:
            return "idle"
        return "ok"

    return {
        "is_active": active,
        "mode": cfg.mode,
        "agents": {
            "intelligence": light("intelligence"),
            "prospecting": light("prospecting"),
            "outreach": light("outreach"),
            "content": light("content"),
            "pipeline": light("pipeline"),
            "analytics": light("analytics"),
        },
        "circuit_breakers": breakers,
    }
