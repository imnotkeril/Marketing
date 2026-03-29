from datetime import datetime, timezone
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.db.models.autopilot import ABExperiment, AutopilotTask
from app.core.db.session import get_db
from app.core.deps import optional_api_key
from app.modules.autopilot import graph, service

router = APIRouter(prefix="/autopilot", tags=["autopilot"])
Auth = Annotated[None, Depends(optional_api_key)]


class ConfigBody(BaseModel):
    goals: dict | None = None
    budget_monthly_usd: float | None = None
    mode: str = "semi"
    is_active: bool = False
    constraints: dict | None = None


class SetupBody(BaseModel):
    """§12 POST /setup — initial vertical, goals, budget, timezone (stored in goals/constraints)."""

    business_vertical: str | None = None
    timezone: str | None = None
    goals: dict | None = None
    budget_monthly_usd: float | None = None
    mode: str = "semi"


class TaskCreateBody(BaseModel):
    task_type: str
    payload: dict | None = None


def _config_dict(c: Any) -> dict[str, Any]:
    return {
        "id": str(c.id),
        "goals": c.goals,
        "budget_monthly_usd": float(c.budget_monthly_usd) if c.budget_monthly_usd else None,
        "constraints": c.constraints,
        "mode": c.mode,
        "is_active": c.is_active,
    }


@router.post("/setup")
def setup(_: Auth, body: SetupBody, db: Session = Depends(get_db)) -> dict[str, Any]:
    from decimal import Decimal

    c = service.get_or_create_config(db)
    g = dict(c.goals or {})
    if body.goals is not None:
        g.update(body.goals)
    if body.business_vertical:
        g["business_vertical"] = body.business_vertical
    if body.timezone:
        g["timezone"] = body.timezone
    c.goals = g
    if body.budget_monthly_usd is not None:
        c.budget_monthly_usd = Decimal(str(body.budget_monthly_usd))
    c.mode = body.mode
    db.commit()
    return {"ok": True, "config": _config_dict(service.get_or_create_config(db))}


@router.get("/config")
def get_config(_: Auth, db: Session = Depends(get_db)) -> dict[str, Any]:
    return _config_dict(service.get_or_create_config(db))


@router.put("/config")
def put_config(_: Auth, body: ConfigBody, db: Session = Depends(get_db)) -> dict[str, Any]:
    from decimal import Decimal

    c = service.get_or_create_config(db)
    if body.goals is not None:
        c.goals = body.goals
    if body.budget_monthly_usd is not None:
        c.budget_monthly_usd = Decimal(str(body.budget_monthly_usd))
    if body.constraints is not None:
        c.constraints = body.constraints
    c.mode = body.mode
    c.is_active = body.is_active
    db.commit()
    return {"ok": True}


@router.post("/start")
def start(_: Auth, db: Session = Depends(get_db)) -> dict[str, Any]:
    c = service.get_or_create_config(db)
    c.is_active = True
    db.commit()
    return {"ok": True, "is_active": True}


@router.post("/pause")
def pause(_: Auth, db: Session = Depends(get_db)) -> dict[str, Any]:
    c = service.get_or_create_config(db)
    c.is_active = False
    db.commit()
    return {"ok": True, "is_active": False}


@router.get("/status")
def status(_: Auth, db: Session = Depends(get_db)) -> dict[str, Any]:
    cfg = service.get_or_create_config(db)
    base = service.agent_status_payload(db)
    cons = cfg.constraints or {}
    return {
        **base,
        "budget_monthly_usd": float(cfg.budget_monthly_usd) if cfg.budget_monthly_usd else None,
        "last_daily_cycle_at": cons.get("last_daily_cycle_at"),
        "goals": cfg.goals,
    }


@router.post("/daily-cycle")
def daily_cycle(_: Auth, db: Session = Depends(get_db)) -> dict[str, Any]:
    c = service.get_or_create_config(db)
    state = service.collect_state(db)
    goals = {**(c.goals or {}), "live_state": state}
    result = graph.run_daily_cycle(goals)

    cons = dict(c.constraints or {})
    cons["last_daily_cycle_at"] = datetime.now(timezone.utc).isoformat()
    c.constraints = cons
    db.commit()

    service.log_decision(
        db,
        "daily_cycle",
        (result.get("daily_plan") or "")[:2000],
        {"decisions": result.get("decisions"), "live_state": state},
        agent="MasterOrchestrator",
        action="daily_plan",
        data_used=[
            {"metric": "open_deals", "value": state.get("open_deals")},
            {"metric": "pipeline_value_usd", "value": state.get("pipeline_value_usd")},
        ],
        alternatives=[{"action": "defer_outreach", "reason": "if reply_rate drops"}],
        confidence=72,
        requires_approval=False,
    )
    service.pinecone_upsert_stub(result.get("daily_plan", ""), {"type": "daily_plan"})

    perf = service.aggregate_performance(db)
    service.persist_performance_snapshot(db, perf, period="daily")
    tripped = service.evaluate_circuit_breakers(db)

    out = dict(result)
    out["circuit_breakers_tripped"] = tripped
    return out


@router.get("/tasks")
def list_tasks(
    _: Auth,
    db: Session = Depends(get_db),
    task_status: Annotated[str | None, Query(alias="status")] = "all",
) -> dict[str, Any]:
    q = db.query(AutopilotTask).order_by(AutopilotTask.created_at.desc())
    f = (task_status or "all").lower()
    if f == "pending":
        q = q.filter(AutopilotTask.status.in_(("pending", "running")))
    elif f == "completed":
        q = q.filter(~AutopilotTask.status.in_(("pending", "running")))
    rows = q.limit(100).all()
    return {
        "items": [
            {
                "id": str(r.id),
                "task_type": r.task_type,
                "status": r.status,
                "approval_required": r.approval_required,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ]
    }


@router.post("/tasks")
def create_task(
    _: Auth,
    body: TaskCreateBody,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    t = service.create_task(db, body.task_type, body.payload)
    return {"id": str(t.id)}


@router.post("/tasks/{task_id}/approve")
def approve_task_ep(_: Auth, task_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    import uuid

    try:
        tid = uuid.UUID(task_id)
    except ValueError:
        raise HTTPException(400, "bad id") from None
    t = service.approve_task(db, tid)
    if not t:
        raise HTTPException(404, "Not found")
    return {"ok": True}


@router.get("/decisions")
def list_decisions_ep(
    _: Auth,
    db: Session = Depends(get_db),
    limit: int = Query(100, ge=1, le=200),
) -> dict[str, Any]:
    rows = service.list_decisions(db, limit=limit)
    return {"items": [service.decision_to_api(r) for r in rows]}


@router.post("/decisions/{decision_id}/approve")
def approve_decision_ep(_: Auth, decision_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    import uuid

    try:
        did = uuid.UUID(decision_id)
    except ValueError:
        raise HTTPException(400, "bad id") from None
    d = service.approve_decision(db, did)
    if not d:
        raise HTTPException(404, "Not found or not pending")
    return {"ok": True, "decision": service.decision_to_api(d)}


@router.post("/decisions/{decision_id}/reject")
def reject_decision_ep(_: Auth, decision_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    import uuid

    try:
        did = uuid.UUID(decision_id)
    except ValueError:
        raise HTTPException(400, "bad id") from None
    d = service.reject_decision(db, did)
    if not d:
        raise HTTPException(404, "Not found or not pending")
    return {"ok": True, "decision": service.decision_to_api(d)}


@router.get("/performance")
def performance(_: Auth, db: Session = Depends(get_db)) -> dict[str, Any]:
    return service.aggregate_performance(db)


@router.get("/report/weekly")
def weekly_report(_: Auth, db: Session = Depends(get_db)) -> dict[str, Any]:
    md = service.build_weekly_report_markdown(db)
    return {"format": "markdown", "content": md, "generated_at": datetime.now(timezone.utc).isoformat()}


@router.get("/experiments")
def experiments(_: Auth, db: Session = Depends(get_db)) -> dict[str, Any]:
    rows = db.query(ABExperiment).order_by(ABExperiment.created_at.desc()).limit(50).all()
    return {
        "items": [
            {
                "id": str(r.id),
                "name": r.name,
                "config": r.config,
                "results": r.results,
                "status": r.status,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ]
    }


class ExperimentCreate(BaseModel):
    name: str
    config: dict | None = None


class ExperimentUpdate(BaseModel):
    results: dict | None = None
    status: str | None = None


@router.post("/experiments")
def create_experiment(_: Auth, body: ExperimentCreate, db: Session = Depends(get_db)) -> dict[str, Any]:
    exp = ABExperiment(name=body.name, config=body.config)
    db.add(exp)
    db.commit()
    db.refresh(exp)
    return {"id": str(exp.id)}


@router.put("/experiments/{exp_id}")
def update_experiment(_: Auth, exp_id: str, body: ExperimentUpdate, db: Session = Depends(get_db)) -> dict[str, Any]:
    import uuid as _uuid

    try:
        eid = _uuid.UUID(exp_id)
    except ValueError:
        raise HTTPException(400, "bad id") from None
    exp = db.get(ABExperiment, eid)
    if not exp:
        raise HTTPException(404, "Not found")
    if body.results is not None:
        exp.results = body.results
    if body.status is not None:
        exp.status = body.status
    db.commit()
    return {"ok": True}


class SafetyCheckBody(BaseModel):
    action_type: str
    count: int = 1


@router.post("/safety-check")
def safety_check(_: Auth, body: SafetyCheckBody, db: Session = Depends(get_db)) -> dict[str, Any]:
    return service.safety_check(db, body.action_type, body.count)


@router.post("/circuit-breaker/reset")
def circuit_breaker_reset(_: Auth, db: Session = Depends(get_db)) -> dict[str, Any]:
    return service.circuit_breaker_reset(db)
