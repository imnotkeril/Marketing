from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.db.session import get_db
from app.core.deps import optional_api_key
from app.core.db.models.company import Company
from app.core.db.models.outreach import OutreachMessage, OutreachSequence
from app.modules.outreach import service
from app.modules.outreach.schemas import (
    BatchGenerateRequest,
    GenerateRequest,
    MessageEdit,
    SequenceCreate,
    SequenceMessageCreate,
)

router = APIRouter(prefix="/outreach", tags=["outreach"])
Auth = Annotated[None, Depends(optional_api_key)]


@router.post("/generate")
async def generate(_: Auth, body: GenerateRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        contact = body.contact.model_dump() if body.contact else None
        return await service.generate_message(
            db,
            company_id=body.company_id,
            contact=contact,
            platform=body.platform,
            tone=body.tone,
            language=body.language,
            message_type=body.message_type,
            product_description=body.product_description,
            cta_type=body.cta_type,
            previous_message_body=body.previous_message_body,
            followup_angle=body.followup_angle,
            ab_variant=body.ab_variant,
        )
    except ValueError as e:
        raise HTTPException(404, str(e)) from e


@router.post("/batch")
async def batch_generate(_: Auth, body: BatchGenerateRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    contact = body.contact.model_dump() if body.contact else None
    items = await service.batch_generate_messages(
        db,
        company_ids=list(body.company_ids),
        contact=contact,
        platform=body.platform,
        tone=body.tone,
        language=body.language,
        message_type=body.message_type,
        product_description=body.product_description,
        cta_type=body.cta_type,
        ab_variant=body.ab_variant,
        limit=10,
    )
    return {"items": items}


@router.post("/sequence/create")
async def create_sequence(
    _: Auth,
    body: SequenceCreate,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    contact = body.contact.model_dump() if body.contact else None
    seq = service.create_sequence(db, body.name, body.company_id, contact)
    return {"id": str(seq.id)}


@router.post("/sequences/{seq_id}/messages")
def append_sequence_message(
    _: Auth,
    seq_id: UUID,
    body: SequenceMessageCreate,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    from datetime import datetime as _dt

    sched: _dt | None = None
    if body.scheduled_at:
        sched = _dt.fromisoformat(body.scheduled_at)
    try:
        msg = service.append_message_to_sequence(
            db,
            seq_id,
            platform=body.platform,
            body=body.body,
            subject=body.subject,
            step_number=body.step_number,
            generation_context=body.generation_context,
            ab_variant=body.ab_variant,
            scheduled_at=sched,
            day_offset=body.day_offset,
        )
    except ValueError as e:
        raise HTTPException(404, str(e)) from e
    return {"id": str(msg.id), "step_number": msg.step_number, "scheduled_at": msg.scheduled_at.isoformat() if msg.scheduled_at else None}


@router.get("/sequences")
def list_sequences(_: Auth, db: Session = Depends(get_db)) -> dict[str, Any]:
    rows = db.query(OutreachSequence).order_by(OutreachSequence.created_at.desc()).all()
    items = []
    for r in rows:
        cname = None
        if r.company_id:
            c = db.get(Company, r.company_id)
            cname = c.name if c else None
        items.append(
            {
                "id": str(r.id),
                "name": r.name,
                "company_id": str(r.company_id) if r.company_id else None,
                "company_name": cname,
                "contact_name": r.contact_name,
                "contact_email": r.contact_email,
                "contact_linkedin": r.contact_linkedin,
                "status": r.status,
                "current_step": r.current_step,
                "updated_at": r.updated_at.isoformat() if r.updated_at else None,
            }
        )
    return {"items": items}


@router.get("/sequences/{seq_id}")
def get_sequence(_: Auth, seq_id: UUID, db: Session = Depends(get_db)) -> dict[str, Any]:
    seq = db.get(OutreachSequence, seq_id)
    if not seq:
        raise HTTPException(404, "Not found")
    msgs = (
        db.query(OutreachMessage)
        .filter(OutreachMessage.sequence_id == seq_id)
        .order_by(OutreachMessage.step_number)
        .all()
    )
    return {
        "id": str(seq.id),
        "name": seq.name,
        "company_id": str(seq.company_id) if seq.company_id else None,
        "status": seq.status,
        "current_step": seq.current_step,
        "messages": [
            {
                "id": str(m.id),
                "step": m.step_number,
                "platform": m.platform,
                "subject": m.subject,
                "body": m.body,
                "status": m.status,
                "scheduled_at": m.scheduled_at.isoformat() if m.scheduled_at else None,
                "sent_at": m.sent_at.isoformat() if m.sent_at else None,
                "generation_context": m.generation_context,
                "ab_variant": m.ab_variant,
            }
            for m in msgs
        ],
    }


@router.put("/messages/{msg_id}")
def edit_message(
    _: Auth,
    msg_id: UUID,
    body: MessageEdit,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    from datetime import datetime as _dt

    m = db.get(OutreachMessage, msg_id)
    if not m:
        raise HTTPException(404, "Not found")
    if body.subject is not None:
        m.subject = body.subject
    if body.body is not None:
        m.body = body.body
    if body.scheduled_at is not None:
        m.scheduled_at = _dt.fromisoformat(body.scheduled_at)
    if body.status is not None:
        allowed = {"draft", "scheduled", "sent", "replied", "bounced"}
        if body.status not in allowed:
            raise HTTPException(400, f"status must be one of {allowed}")
        m.status = body.status
    db.commit()
    return {"id": str(m.id)}


@router.post("/messages/{msg_id}/send")
def mark_sent(_: Auth, msg_id: UUID, db: Session = Depends(get_db)) -> dict[str, Any]:
    from datetime import datetime, timezone

    m = db.get(OutreachMessage, msg_id)
    if not m:
        raise HTTPException(404, "Not found")
    m.status = "sent"
    m.sent_at = datetime.now(timezone.utc)
    db.commit()
    return {"ok": True}


@router.post("/messages/{msg_id}/replied")
def mark_replied(_: Auth, msg_id: UUID, db: Session = Depends(get_db)) -> dict[str, Any]:
    from datetime import datetime, timezone

    m = db.get(OutreachMessage, msg_id)
    if not m:
        raise HTTPException(404, "Not found")
    m.status = "replied"
    m.replied_at = datetime.now(timezone.utc)
    db.commit()
    return {"ok": True}


@router.post("/messages/{msg_id}/bounced")
def mark_bounced(_: Auth, msg_id: UUID, db: Session = Depends(get_db)) -> dict[str, Any]:
    m = db.get(OutreachMessage, msg_id)
    if not m:
        raise HTTPException(404, "Not found")
    m.status = "bounced"
    db.commit()
    return {"ok": True}


@router.get("/stats")
def stats(_: Auth, db: Session = Depends(get_db)) -> dict[str, Any]:
    return service.outreach_stats(db)


@router.get("/pending")
def pending(_: Auth, db: Session = Depends(get_db)) -> dict[str, Any]:
    return {"items": service.pending_today(db)}
