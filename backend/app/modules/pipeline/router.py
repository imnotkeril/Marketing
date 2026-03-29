from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.db.session import get_db
from app.core.deps import optional_api_key
from app.core.db.models.pipeline import Activity, Deal, Task
from app.modules.pipeline import service
from app.modules.pipeline.schemas import (
    DealCreate,
    DealNotesRequest,
    DealUpdate,
    MeetingNotesRequest,
    StageUpdate,
    TaskCreate,
)

router = APIRouter(prefix="/pipeline", tags=["pipeline"])
Auth = Annotated[None, Depends(optional_api_key)]


@router.get("/deals")
def list_deals(
    _: Auth,
    stage: str | None = Query(None),
    min_deal_score: int | None = Query(None, ge=0, le=100),
    max_deal_score: int | None = Query(None, ge=0, le=100),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    items = service.list_deals_filtered(
        db, stage=stage, min_deal_score=min_deal_score, max_deal_score=max_deal_score
    )
    return {"items": items}


@router.get("/deals/{deal_id}")
def get_deal(_: Auth, deal_id: UUID, db: Session = Depends(get_db)) -> dict[str, Any]:
    data = service.get_deal_detail(db, deal_id)
    if not data:
        raise HTTPException(404, "Not found")
    return data


@router.post("/deals")
def create_deal(_: Auth, body: DealCreate, db: Session = Depends(get_db)) -> dict[str, Any]:
    prob = service.STAGE_PROBABILITY.get(body.stage.lower(), 5)
    d = Deal(
        company_id=body.company_id,
        name=body.name,
        stage=body.stage,
        value=body.value,
        currency=body.currency,
        probability=prob,
        expected_close_date=body.expected_close_date,
        source=body.source,
        owner=body.owner or "me",
    )
    db.add(d)
    db.commit()
    db.refresh(d)
    return {"id": str(d.id)}


@router.put("/deals/{deal_id}/stage")
def update_deal_stage(
    _: Auth,
    deal_id: UUID,
    body: StageUpdate,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    d = db.get(Deal, deal_id)
    if not d:
        raise HTTPException(404, "Not found")
    service.apply_stage_change(d, body.stage)
    db.commit()
    return {"id": str(d.id), "stage": d.stage, "probability": d.probability}


@router.patch("/deals/{deal_id}")
def update_deal(
    _: Auth,
    deal_id: UUID,
    body: DealUpdate,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    d = db.get(Deal, deal_id)
    if not d:
        raise HTTPException(404, "Not found")
    if body.stage is not None:
        service.apply_stage_change(d, body.stage)
    if body.value is not None:
        d.value = body.value
    if body.probability is not None:
        d.probability = body.probability
    if body.deal_score is not None:
        d.deal_score = body.deal_score
    if body.expected_close_date is not None:
        d.expected_close_date = body.expected_close_date
    if body.lost_reason is not None:
        d.lost_reason = body.lost_reason
    from datetime import datetime, timezone

    d.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {"id": str(d.id)}


@router.post("/deals/{deal_id}/notes")
async def add_deal_notes(
    _: Auth,
    deal_id: UUID,
    body: DealNotesRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        act = await service.process_meeting_notes(db, deal_id, body.raw_notes)
        deal = db.get(Deal, deal_id)
        tasks_created = db.query(Task).filter(Task.activity_id == act.id).count()
    except ValueError as e:
        raise HTTPException(404, str(e)) from e
    return {
        "activity_id": str(act.id),
        "summary": act.ai_summary,
        "deal_score": deal.deal_score if deal else None,
        "ai_extracted_info": act.ai_extracted_info,
        "tasks_created": tasks_created,
    }


@router.post("/activities/meeting-notes")
async def meeting_notes_legacy(_: Auth, body: MeetingNotesRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        act = await service.process_meeting_notes(db, body.deal_id, body.raw_notes)
    except ValueError as e:
        raise HTTPException(404, str(e)) from e
    return {"activity_id": str(act.id), "summary": act.ai_summary}


@router.get("/deals/{deal_id}/activities")
def list_activities(_: Auth, deal_id: UUID, db: Session = Depends(get_db)) -> dict[str, Any]:
    rows = db.query(Activity).filter(Activity.deal_id == deal_id).order_by(Activity.created_at.desc()).all()
    return {"items": [service.activity_to_item(r) for r in rows]}


@router.post("/tasks")
def create_task(_: Auth, body: TaskCreate, db: Session = Depends(get_db)) -> dict[str, Any]:
    t = Task(deal_id=body.deal_id, title=body.title, due_date=body.due_date, priority=body.priority, owner=body.owner)
    db.add(t)
    db.commit()
    db.refresh(t)
    return {"id": str(t.id)}


@router.get("/tasks")
def list_tasks(_: Auth, db: Session = Depends(get_db)) -> dict[str, Any]:
    return {"items": service.list_pending_tasks(db)}


@router.put("/tasks/{task_id}/done")
def task_done(_: Auth, task_id: UUID, db: Session = Depends(get_db)) -> dict[str, Any]:
    ok = service.mark_task_done(db, task_id)
    if not ok:
        raise HTTPException(404, "Task not found")
    return {"ok": True}


@router.get("/forecast")
def forecast(_: Auth, db: Session = Depends(get_db)) -> dict[str, Any]:
    return service.forecast_metrics(db)


@router.get("/forecast/by-period")
def forecast_periods(_: Auth, db: Session = Depends(get_db)) -> dict[str, Any]:
    return {"items": service.forecast_by_period(db)}


@router.post("/deals/{deal_id}/recalc-score")
def recalc_deal_score(_: Auth, deal_id: UUID, db: Session = Depends(get_db)) -> dict[str, Any]:
    d = db.get(Deal, deal_id)
    if not d:
        raise HTTPException(404, "Not found")
    new_score = service.compute_deal_score(db, d)
    d.deal_score = new_score
    from datetime import datetime, timezone

    d.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {"id": str(d.id), "deal_score": new_score}


@router.get("/stats")
def stats(_: Auth, db: Session = Depends(get_db)) -> dict[str, Any]:
    return service.pipeline_stats(db)
