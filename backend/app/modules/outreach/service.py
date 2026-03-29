"""M3 Outreach — personalized pitches and sequences (APEX_M3)."""

from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.core.ai_router.router import AIRouter
from app.core.db.models.company import Company
from app.core.db.models.outreach import OutreachMessage, OutreachSequence
from app.modules.intelligence import service as intel_service

router_ai = AIRouter()

# §2.3 — base system rules; tone/language/platform/max filled per request.
SYSTEM_TEMPLATE = """You are an expert B2B sales copywriter. You write personalized outreach messages that:

1. Reference SPECIFIC recent events about the company (not generic compliments)
2. Connect their situation to a concrete outcome/result
3. Sound like a human wrote it, not AI
4. Have ONE clear CTA
5. Are appropriately concise for the platform

NEVER use: "I hope this finds you well", "I came across your profile",
"synergy", "leverage", "I wanted to reach out", "touch base"

Tone: {tone}
Language: {language}
Platform: {platform}
Max length: {max_length_line}
"""


def _format_triggers(triggers: list[Any]) -> str:
    """§2.4 — readable TOP TRIGGERS block."""
    lines = []
    for i, t in enumerate(triggers[:3], 1):
        if not isinstance(t, dict):
            continue
        title = (t.get("title") or "").strip()
        typ = (t.get("type") or "").strip()
        dt = (t.get("date") or "").strip()
        src = (t.get("source") or "").strip()
        w = (t.get("weight") or "").strip()
        parts = [f"{i}. {title}" if title else f"{i}."]
        meta = " · ".join(x for x in [typ, dt, src, w] if x)
        if meta:
            parts.append(f"   ({meta})")
        lines.append("\n".join(parts))
    return "\n".join(lines) if lines else "(No structured triggers — use industry and angle only.)"


def _limits_line(message_type: str, platform: str) -> tuple[str, str]:
    """
    §2.2 — return (max_length_line_for_system_prompt, constraint_hint_for_user).
    Uses words for prose, characters for LinkedIn connection note.
    """
    mt = (message_type or "cold_email").lower()
    pl = (platform or "email").lower()

    if mt == "linkedin_connection" or (pl == "linkedin_connection" and mt == "cold_email"):
        return "~300 characters (hard limit)", "The entire message body must be at most 300 characters including spaces."

    specs: dict[str, tuple[int, int]] = {
        "cold_email": (150, 250),
        "linkedin_inmail": (100, 200),
        "follow_up_1": (50, 100),
        "follow_up_2": (30, 60),
        "meeting_request": (100, 150),
    }
    lo, hi = specs.get(mt, (120, 220))
    mid = (lo + hi) // 2
    return f"~{mid} words (target range {lo}-{hi} words)", f"Target about {mid} words (stay within {lo}-{hi} words)."


def _build_user_prompt(
    *,
    message_type: str,
    comp: Company,
    contact: dict[str, Any],
    triggers_formatted: str,
    recommended_angle: str,
    product_description: str,
    cta_type: str,
    platform: str,
    tone: str,
    language: str,
    constraint_hint: str,
    previous_message_body: str | None,
    followup_angle: str | None,
    days_since_last: int | None = None,
) -> str:
    blocks = [
        f"Generate a {message_type} for:",
        "",
        f"COMPANY: {comp.name} ({comp.industry}, {comp.size}, {comp.location or comp.country})",
        f"CONTACT: {contact.get('name') or 'Decision maker'}, {contact.get('role') or ''}",
        f"CONTACT'S RECENT POST: \"{contact.get('recent_post') or 'N/A'}\"",
        "",
        "TOP TRIGGERS (use these as hooks):",
        triggers_formatted,
        "",
        f"RECOMMENDED ANGLE: {recommended_angle or 'N/A'}",
        "",
        f"MY PRODUCT/SERVICE: {product_description or 'Our B2B solution'}",
        "",
        "Requirements:",
        "- Start with the most compelling trigger",
        "- Connect trigger → their likely pain → our solution → result",
        f"- CTA: {cta_type}",
        "- Do NOT mention you found this via a tool",
        f"- {constraint_hint}",
    ]
    if previous_message_body:
        ds = f"~{days_since_last}" if days_since_last is not None else "unknown"
        angle = followup_angle or "add social proof or a fresh trigger"
        blocks.extend(
            [
                "",
                "FOLLOW-UP CONTEXT (§3.2):",
                f"Previous message you wrote to them:\n---\n{previous_message_body[:4000]}\n---",
                f"Days since last: {ds}. New angle to try: {angle}",
            ]
        )
    return "\n".join(blocks)


def _parse_json_object(text: str) -> dict[str, Any]:
    text = text.strip()
    m = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    if m:
        text = m.group(1).strip()
    return json.loads(text)


async def generate_message(
    db: Session,
    *,
    company_id: uuid.UUID,
    contact: dict | None,
    platform: str,
    tone: str,
    language: str,
    message_type: str,
    product_description: str | None,
    cta_type: str,
    previous_message_body: str | None = None,
    followup_angle: str | None = None,
    ab_variant: str | None = None,
) -> dict[str, Any]:
    comp = db.get(Company, company_id)
    if not comp:
        raise ValueError("Company not found")
    intel = intel_service.get_latest_intelligence(db, company_id)
    triggers = (intel or {}).get("triggers") or []
    if not isinstance(triggers, list):
        triggers = []
    top = [t for t in triggers[:3] if isinstance(t, dict)]
    angle = (intel or {}).get("recommended_angle") or ""
    contact_d = contact or {}

    triggers_formatted = _format_triggers(top)
    max_length_line, constraint_hint = _limits_line(message_type, platform)

    system = SYSTEM_TEMPLATE.format(
        tone=tone,
        language=language,
        platform=platform,
        max_length_line=max_length_line,
    )

    days_since_last: int | None = None
    if previous_message_body and comp:
        last_sent = db.execute(
            select(OutreachMessage)
            .join(OutreachSequence)
            .where(
                OutreachSequence.company_id == comp.id,
                OutreachMessage.sent_at.isnot(None),
            )
            .order_by(OutreachMessage.sent_at.desc())
            .limit(1)
        ).scalar_one_or_none()
        if last_sent and last_sent.sent_at:
            days_since_last = max(0, (datetime.now(timezone.utc) - last_sent.sent_at).days)

    user = _build_user_prompt(
        message_type=message_type,
        comp=comp,
        contact=contact_d,
        triggers_formatted=triggers_formatted,
        recommended_angle=angle,
        product_description=product_description or "",
        cta_type=cta_type,
        platform=platform,
        tone=tone,
        language=language,
        constraint_hint=constraint_hint,
        previous_message_body=previous_message_body,
        followup_angle=followup_angle,
        days_since_last=days_since_last,
    )

    mt = (message_type or "").lower()
    wants_email_json = (platform or "").lower() == "email" and mt in (
        "cold_email",
        "meeting_request",
        "follow_up_1",
        "follow_up_2",
    )
    wants_inmail_json = mt == "linkedin_inmail"
    if wants_email_json:
        user += '\n\nRespond with ONLY valid JSON: {"subject":"...","body":"..."} — subject line required.'
    elif wants_inmail_json:
        user += '\n\nRespond with ONLY valid JSON: {"body":"..."} — InMail body only, no subject field.'

    raw = await router_ai.complete_text("text_generation", system, user, db)

    subject: str | None = None
    body: str

    if wants_email_json or wants_inmail_json:
        try:
            obj = _parse_json_object(raw)
            if wants_email_json:
                subject = obj.get("subject")
                if isinstance(subject, str):
                    subject = subject.strip() or None
            body = (obj.get("body") or "").strip()
        except (json.JSONDecodeError, TypeError):
            body = raw.strip()
    else:
        body = raw.strip()

    if (mt == "linkedin_connection" or (platform or "").lower() == "linkedin_connection") and len(body) > 300:
        body = body[:297] + "..."

    ctx: dict[str, Any] = {
        "triggers_used": top,
        "recommended_angle": angle,
        "ab_variant": ab_variant,
    }

    return {
        "subject": subject,
        "body": body,
        "platform": platform,
        "message_type": message_type,
        "generation_context": ctx,
    }


async def batch_generate_messages(
    db: Session,
    *,
    company_ids: list[uuid.UUID],
    contact: dict | None,
    platform: str,
    tone: str,
    language: str,
    message_type: str,
    product_description: str | None,
    cta_type: str,
    ab_variant: str | None = None,
    limit: int = 10,
) -> list[dict[str, Any]]:
    """§6 bulk generate for multiple companies (same settings)."""
    items: list[dict[str, Any]] = []
    for cid in company_ids[:limit]:
        try:
            one = await generate_message(
                db,
                company_id=cid,
                contact=contact,
                platform=platform,
                tone=tone,
                language=language,
                message_type=message_type,
                product_description=product_description,
                cta_type=cta_type,
                ab_variant=ab_variant,
            )
            items.append({"company_id": str(cid), "ok": True, **one})
        except Exception as e:
            items.append({"company_id": str(cid), "ok": False, "error": str(e)})
    return items


def create_sequence(
    db: Session,
    name: str,
    company_id: uuid.UUID | None,
    contact: dict | None,
) -> OutreachSequence:
    c = contact or {}
    seq = OutreachSequence(
        name=name,
        company_id=company_id,
        contact_name=c.get("name"),
        contact_role=c.get("role"),
        contact_email=c.get("email"),
        contact_linkedin=c.get("linkedin"),
    )
    db.add(seq)
    db.commit()
    db.refresh(seq)
    return seq


def append_message_to_sequence(
    db: Session,
    sequence_id: uuid.UUID,
    *,
    platform: str,
    body: str,
    subject: str | None = None,
    step_number: int | None = None,
    generation_context: dict[str, Any] | None = None,
    ab_variant: str | None = None,
    scheduled_at: datetime | None = None,
    day_offset: int | None = None,
) -> OutreachMessage:
    seq = db.get(OutreachSequence, sequence_id)
    if not seq:
        raise ValueError("Sequence not found")

    if step_number is None:
        m = db.scalar(
            select(func.max(OutreachMessage.step_number)).where(OutreachMessage.sequence_id == sequence_id)
        )
        step_number = (m or 0) + 1

    sched = scheduled_at
    if sched is None and day_offset is not None:
        sched = seq.created_at + timedelta(days=day_offset)

    msg = OutreachMessage(
        sequence_id=sequence_id,
        step_number=step_number,
        platform=platform,
        subject=subject,
        body=body,
        generation_context=generation_context,
        ab_variant=ab_variant,
        scheduled_at=sched,
    )
    db.add(msg)
    seq.updated_at = datetime.now(timezone.utc)
    seq.current_step = max(seq.current_step or 0, step_number)
    db.commit()
    db.refresh(msg)
    return msg


def outreach_stats(db: Session) -> dict[str, Any]:
    """§5 stats — totals + per-step reply/sent style metrics."""
    total = db.scalar(select(func.count()).select_from(OutreachMessage)) or 0
    replied = (
        db.scalar(select(func.count()).select_from(OutreachMessage).where(OutreachMessage.status == "replied")) or 0
    )
    sent = db.scalar(select(func.count()).select_from(OutreachMessage).where(OutreachMessage.status == "sent")) or 0
    bounced = (
        db.scalar(select(func.count()).select_from(OutreachMessage).where(OutreachMessage.status == "bounced")) or 0
    )
    bounce_rate = round(bounced / sent, 4) if sent else None

    step_nums = [r[0] for r in db.query(OutreachMessage.step_number).distinct().order_by(OutreachMessage.step_number).all()]
    by_step = []
    for step in step_nums:
        cnt = (
            db.scalar(
                select(func.count()).select_from(OutreachMessage).where(OutreachMessage.step_number == step)
            )
            or 0
        )
        sn_i = (
            db.scalar(
                select(func.count())
                .select_from(OutreachMessage)
                .where(OutreachMessage.step_number == step, OutreachMessage.status == "sent")
            )
            or 0
        )
        rep_i = (
            db.scalar(
                select(func.count())
                .select_from(OutreachMessage)
                .where(OutreachMessage.step_number == step, OutreachMessage.status == "replied")
            )
            or 0
        )
        by_step.append(
            {
                "step": step,
                "messages": cnt,
                "sent": sn_i,
                "replied": rep_i,
                "reply_rate": round(rep_i / sn_i, 3) if sn_i else None,
            }
        )

    reply_rate = round(replied / sent, 3) if sent else None
    ab_rows = (
        db.query(OutreachMessage.ab_variant, func.count(OutreachMessage.id))
        .where(OutreachMessage.ab_variant.isnot(None))
        .group_by(OutreachMessage.ab_variant)
        .all()
    )
    ab_counts = {str(k): v for k, v in ab_rows if k}

    return {
        "messages_total": total,
        "sent": sent,
        "replied": replied,
        "bounced": bounced,
        "reply_rate": reply_rate,
        "bounce_rate": bounce_rate,
        "by_step": by_step,
        "ab_variants": ab_counts,
    }


def pending_today(db: Session) -> list[dict[str, Any]]:
    """§5 — draft messages or scheduled for today (UTC)."""
    start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    from datetime import timedelta

    end = start + timedelta(days=1)

    rows = (
        db.query(OutreachMessage)
        .filter(
            or_(
                OutreachMessage.status == "draft",
                and_(
                    OutreachMessage.status == "scheduled",
                    OutreachMessage.scheduled_at.isnot(None),
                    OutreachMessage.scheduled_at >= start,
                    OutreachMessage.scheduled_at < end,
                ),
            )
        )
        .order_by(OutreachMessage.scheduled_at.asc().nulls_last(), OutreachMessage.created_at.asc())
        .all()
    )

    out = []
    for m in rows:
        seq = db.get(OutreachSequence, m.sequence_id)
        out.append(
            {
                "id": str(m.id),
                "sequence_id": str(m.sequence_id),
                "step_number": m.step_number,
                "platform": m.platform,
                "status": m.status,
                "subject": m.subject,
                "scheduled_at": m.scheduled_at.isoformat() if m.scheduled_at else None,
                "sequence_name": seq.name if seq else None,
                "company_id": str(seq.company_id) if seq and seq.company_id else None,
            }
        )
    return out
