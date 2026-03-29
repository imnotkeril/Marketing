from datetime import datetime, timezone
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from app.core.db.session import get_db
from app.core.deps import optional_api_key
from app.core.db.models.content import (
    ContentCalendarEntry,
    ContentDraft,
    ContentSource,
    ContentStylePreset,
    RawPost,
)
from app.modules.content import service
from app.modules.content.schemas import (
    CalendarEntryCreate,
    CalendarEntryPatch,
    ContentSourceCreate,
    ContentSourcePatch,
    DraftPatchRequest,
    DraftSynthesizeBatchRequest,
    DraftSynthesizeRequest,
    DraftVideoGenerateRequest,
    RawPostCreate,
    RawPostFromUrlCreate,
    RawPostManualCreate,
    StylePresetAIGenerate,
    StylePresetCreate,
    StylePresetPatch,
)

router = APIRouter(prefix="/content", tags=["content"])
Auth = Annotated[None, Depends(optional_api_key)]


def _merge_style_instructions(db: Session, preset_id: UUID | None, inline: str | None) -> str | None:
    parts: list[str] = []
    if preset_id is not None:
        p = db.get(ContentStylePreset, preset_id)
        if p and (p.instructions or "").strip():
            parts.append(p.instructions.strip())
    if inline and inline.strip():
        parts.append(inline.strip())
    if not parts:
        return None
    return "\n\n".join(parts)


@router.post("/sources")
def create_source(_: Auth, body: ContentSourceCreate, db: Session = Depends(get_db)) -> dict[str, Any]:
    cfg = body.config or {}
    url = (cfg.get("url") or "").strip() if isinstance(cfg.get("url"), str) else ""
    if body.source_type == "web" and url and service.is_telegram_public_url(url):
        raise HTTPException(400, service.telegram_public_url_help())
    if body.source_type == "rss" and url:
        existing = db.query(ContentSource).filter(ContentSource.source_type == "rss").all()
        for row in existing:
            ru = ((row.config or {}).get("url") or "").strip()
            if ru == url:
                return {"id": str(row.id), "duplicate": True}

    s = ContentSource(name=body.name, source_type=body.source_type, config=cfg)
    if body.fetch_interval_minutes is not None:
        s.fetch_interval_minutes = body.fetch_interval_minutes
    db.add(s)
    db.commit()
    db.refresh(s)
    return {"id": str(s.id), "duplicate": False}


@router.get("/sources")
def list_sources(_: Auth, db: Session = Depends(get_db)) -> dict[str, Any]:
    rows = db.query(ContentSource).order_by(ContentSource.created_at.desc()).all()
    return {
        "items": [
            {
                "id": str(r.id),
                "name": r.name,
                "type": r.source_type,
                "config": r.config or {},
                "last_fetched_at": r.last_fetched_at.isoformat() if r.last_fetched_at else None,
                "fetch_interval_minutes": r.fetch_interval_minutes,
                "total_posts_fetched": r.total_posts_fetched,
            }
            for r in rows
        ]
    }


@router.patch("/sources/{source_id}")
def patch_source(_: Auth, source_id: UUID, body: ContentSourcePatch, db: Session = Depends(get_db)) -> dict[str, Any]:
    src = db.get(ContentSource, source_id)
    if not src:
        raise HTTPException(404, "Source not found")
    if body.name is not None:
        src.name = body.name
    if body.config is not None:
        src.config = body.config
    if body.fetch_interval_minutes is not None:
        src.fetch_interval_minutes = body.fetch_interval_minutes
    db.commit()
    db.refresh(src)
    return {"id": str(src.id)}


@router.delete("/sources/{source_id}")
def delete_source(
    _: Auth,
    source_id: UUID,
    db: Session = Depends(get_db),
    purge_raw_posts: bool = False,
) -> dict[str, Any]:
    src = db.get(ContentSource, source_id)
    if not src:
        raise HTTPException(404, "Source not found")
    removed_posts = 0
    if purge_raw_posts:
        removed_posts = (
            db.query(RawPost)
            .filter(RawPost.source_id == src.name, RawPost.source.in_(["rss", "web"]))
            .delete(synchronize_session=False)
        )
    db.delete(src)
    db.commit()
    return {"ok": True, "removed_raw_posts": removed_posts}


@router.post("/sources/{source_id}/ingest")
async def ingest(_: Auth, source_id: UUID, db: Session = Depends(get_db)) -> dict[str, Any]:
    src = db.get(ContentSource, source_id)
    if not src:
        raise HTTPException(404, "Source not found")
    try:
        if src.source_type == "telegram":
            raise ValueError(
                "Telethon / MTProto integration is not implemented yet. "
                "Save your API credentials here; they will be used once the integration is ready. "
                "For now, use an RSS bridge (e.g. RSSHub) to get Telegram channel content."
            )
        if src.source_type == "web":
            return await service.ingest_web(db, source_id)
        return service.ingest_rss(db, source_id)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


@router.get("/formats")
def list_formats(_: Auth) -> dict[str, Any]:
    from app.modules.content.formats import OUTPUT_FORMATS

    return {"items": [{"id": k, "label": v} for k, v in OUTPUT_FORMATS]}


@router.get("/style-presets")
def list_style_presets(_: Auth, db: Session = Depends(get_db)) -> dict[str, Any]:
    rows = db.query(ContentStylePreset).order_by(ContentStylePreset.created_at.desc()).all()
    return {
        "items": [
            {
                "id": str(r.id),
                "name": r.name,
                "instructions": r.instructions,
                "target_platform": r.target_platform,
                "word_count_hint": r.word_count_hint,
                "category": r.category,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }


@router.post("/style-presets")
def create_style_preset(_: Auth, body: StylePresetCreate, db: Session = Depends(get_db)) -> dict[str, Any]:
    p = ContentStylePreset(
        name=body.name.strip(),
        instructions=body.instructions.strip(),
        target_platform=body.target_platform,
        word_count_hint=body.word_count_hint,
        category=body.category,
    )
    db.add(p)
    db.commit()
    db.refresh(p)
    return {"id": str(p.id)}


@router.patch("/style-presets/{preset_id}")
def patch_style_preset(_: Auth, preset_id: UUID, body: StylePresetPatch, db: Session = Depends(get_db)) -> dict[str, Any]:
    p = db.get(ContentStylePreset, preset_id)
    if not p:
        raise HTTPException(404, "Style preset not found")
    if body.name is not None:
        p.name = body.name
    if body.instructions is not None:
        p.instructions = body.instructions
    if body.target_platform is not None:
        p.target_platform = body.target_platform
    if body.word_count_hint is not None:
        p.word_count_hint = body.word_count_hint
    if body.category is not None:
        p.category = body.category
    db.commit()
    db.refresh(p)
    return {"id": str(p.id)}


@router.post("/style-presets/ai-generate")
async def ai_generate_style_preset(
    _: Auth, body: StylePresetAIGenerate, db: Session = Depends(get_db)
) -> dict[str, Any]:
    instructions = await service.ai_generate_template_instructions(
        db, body.description, body.target_platform, body.language
    )
    return {"instructions": instructions}


@router.delete("/style-presets/{preset_id}")
def delete_style_preset(_: Auth, preset_id: UUID, db: Session = Depends(get_db)) -> dict[str, Any]:
    p = db.get(ContentStylePreset, preset_id)
    if not p:
        raise HTTPException(404, "Style preset not found")
    db.delete(p)
    db.commit()
    return {"ok": True}


@router.post("/raw-posts")
def create_raw(_: Auth, body: RawPostCreate, db: Session = Depends(get_db)) -> dict[str, Any]:
    pd = datetime.fromisoformat(body.post_date.replace("Z", "+00:00"))
    rp = RawPost(
        source=body.source,
        source_id=body.source_id,
        source_url=body.source_url,
        raw_text=body.raw_text,
        post_date=pd,
    )
    db.add(rp)
    db.commit()
    db.refresh(rp)
    return {"id": str(rp.id)}


@router.post("/raw-posts/manual")
def create_raw_manual(_: Auth, body: RawPostManualCreate, db: Session = Depends(get_db)) -> dict[str, Any]:
    label = (body.source_label or "pasted").strip() or "pasted"
    rp = RawPost(
        source="manual",
        source_id=label[:200],
        source_url=body.source_url,
        raw_text=body.raw_text[:100000],
        post_date=datetime.now(timezone.utc),
        category=(body.category.strip() if body.category else None),
        status="new",
    )
    db.add(rp)
    db.commit()
    db.refresh(rp)
    return {"id": str(rp.id)}


@router.post("/raw-posts/from-url")
async def create_raw_from_url(_: Auth, body: RawPostFromUrlCreate, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        rp, warning = await service.create_raw_post_from_url(db, body.url, body.label)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    return {"id": str(rp.id), "warning": warning}


@router.get("/raw-posts")
def list_raw_posts(
    _: Auth,
    db: Session = Depends(get_db),
    limit: int = 80,
    status: str | None = None,
    content_source_ids: str | None = None,
    q: str | None = None,
    source_kind: str | None = None,
    category: str | None = None,
) -> dict[str, Any]:
    query = db.query(RawPost).order_by(RawPost.post_date.desc())
    if status:
        query = query.filter(RawPost.status == status)
    if content_source_ids and content_source_ids.strip():
        uids: list[UUID] = []
        for part in content_source_ids.split(","):
            part = part.strip()
            if not part:
                continue
            try:
                uids.append(UUID(part))
            except ValueError:
                continue
        names: list[str] = []
        for uid in uids:
            s = db.get(ContentSource, uid)
            if s:
                names.append(s.name)
        if names:
            query = query.filter(RawPost.source_id.in_(names))
    if q and q.strip():
        query = query.filter(RawPost.raw_text.ilike(f"%{q.strip()}%"))
    if source_kind and source_kind.strip():
        query = query.filter(RawPost.source == source_kind.strip())
    if category and category.strip():
        query = query.filter(RawPost.category == category.strip())
    rows = query.limit(min(limit, 200)).all()

    name_to_sid = {s.name: str(s.id) for s in db.query(ContentSource).all()}

    def preview(t: str, n: int = 160) -> str:
        x = (t or "").replace("\n", " ").strip()
        return x if len(x) <= n else x[: n - 1] + "…"

    return {
        "items": [
            {
                "id": str(r.id),
                "source": r.source,
                "source_id": r.source_id,
                "content_source_id": name_to_sid.get(r.source_id),
                "source_url": r.source_url,
                "preview": preview(r.raw_text),
                "status": r.status,
                "post_date": r.post_date.isoformat() if r.post_date else None,
                "category": r.category,
            }
            for r in rows
        ]
    }


@router.delete("/raw-posts/{post_id}")
def delete_raw_post(_: Auth, post_id: UUID, db: Session = Depends(get_db)) -> dict[str, Any]:
    rp = db.get(RawPost, post_id)
    if not rp:
        raise HTTPException(404, "Raw post not found")
    db.delete(rp)
    db.commit()
    return {"ok": True}


@router.post("/raw-posts/{post_id}/analyze")
async def analyze_post(_: Auth, post_id: UUID, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        rp = await service.analyze_raw_post(db, post_id)
    except ValueError as e:
        raise HTTPException(404, str(e)) from e
    return {"id": str(rp.id), "summary": rp.summary, "tags": rp.tags}


@router.post("/drafts/synthesize")
async def synth(_: Auth, body: DraftSynthesizeRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    style = _merge_style_instructions(db, body.style_preset_id, body.style_instructions)
    d = await service.synthesize_draft(
        db,
        body.topic,
        list(body.raw_post_ids),
        body.output_format,
        language=body.language,
        manual_context=body.manual_context,
        style_instructions=style,
    )
    return {"id": str(d.id), "body": d.body, "format": d.format}


@router.post("/drafts/synthesize-batch")
async def synth_batch(_: Auth, body: DraftSynthesizeBatchRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    style = _merge_style_instructions(db, body.style_preset_id, body.style_instructions)
    drafts = await service.synthesize_batch(
        db,
        body.topic,
        list(body.raw_post_ids),
        body.formats,
        language=body.language,
        manual_context=body.manual_context,
        style_instructions=style,
    )
    return {"items": [{"id": str(d.id), "format": d.format} for d in drafts]}


@router.post("/drafts/{draft_id}/video")
async def draft_video(
    _: Auth,
    draft_id: UUID,
    body: DraftVideoGenerateRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        d = await service.generate_video_for_draft(
            db,
            draft_id,
            video_format=body.video_format,
            video_style=body.video_style,
            language=body.language,
            generate_idea=body.generate_idea,
            generate_script=body.generate_script,
            regenerate_hook_only=body.regenerate_hook_only,
        )
    except ValueError as e:
        raise HTTPException(404, str(e)) from e
    return {
        "id": str(d.id),
        "video_idea": d.video_idea,
        "video_script": d.video_script,
        "video_format": d.video_format,
        "video_style": d.video_style,
        "video_duration_seconds": d.video_duration_seconds,
    }


@router.get("/drafts")
def list_drafts(
    _: Auth,
    db: Session = Depends(get_db),
    fmt: str | None = None,
    status: str | None = None,
    has_video: bool | None = None,
) -> dict[str, Any]:
    q = db.query(ContentDraft).order_by(ContentDraft.created_at.desc())
    if fmt:
        q = q.filter(ContentDraft.format == fmt)
    if status:
        q = q.filter(ContentDraft.status == status)
    if has_video is True:
        q = q.filter((ContentDraft.video_script.isnot(None)) | (ContentDraft.video_idea.isnot(None)))
    rows = q.all()

    def clip(body: str | None, n: int = 400) -> str | None:
        if not body:
            return None
        b = body.strip()
        return b if len(b) <= n else b[: n - 1] + "…"

    return {
        "items": [
            {
                "id": str(r.id),
                "topic": r.topic,
                "format": r.format,
                "status": r.status,
                "language": r.language,
                "tags": r.tags,
                "body_preview": clip(r.body),
                "has_video": bool(r.video_script or r.video_idea),
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ]
    }


@router.get("/drafts/{draft_id}")
def get_draft(_: Auth, draft_id: UUID, db: Session = Depends(get_db)) -> dict[str, Any]:
    d = db.get(ContentDraft, draft_id)
    if not d:
        raise HTTPException(404, "Not found")
    return {
        "id": str(d.id),
        "topic": d.topic,
        "format": d.format,
        "status": d.status,
        "language": d.language,
        "body": d.body,
        "generated_images": d.generated_images,
        "video_idea": d.video_idea,
        "video_script": d.video_script,
        "video_format": d.video_format,
        "video_style": d.video_style,
        "video_duration_seconds": d.video_duration_seconds,
        "created_at": d.created_at.isoformat() if d.created_at else None,
    }


@router.patch("/drafts/{draft_id}")
def patch_draft(_: Auth, draft_id: UUID, body: DraftPatchRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    d = db.get(ContentDraft, draft_id)
    if not d:
        raise HTTPException(404, "Not found")
    if body.status is not None:
        d.status = body.status
    if body.topic is not None:
        d.topic = body.topic
    if body.body is not None:
        d.body = body.body
    if body.tags is not None:
        d.tags = body.tags
    if body.language is not None:
        d.language = body.language
    d.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(d)
    return {"id": str(d.id), "status": d.status}


@router.delete("/drafts/{draft_id}")
def delete_draft(_: Auth, draft_id: UUID, db: Session = Depends(get_db)) -> dict[str, Any]:
    d = db.get(ContentDraft, draft_id)
    if not d:
        raise HTTPException(404, "Not found")
    db.query(ContentCalendarEntry).filter(ContentCalendarEntry.draft_id == draft_id).delete(synchronize_session=False)
    db.delete(d)
    db.commit()
    return {"ok": True}


@router.get("/drafts/{draft_id}/pdf")
def draft_pdf(_: Auth, draft_id: UUID, db: Session = Depends(get_db)) -> Response:
    d = db.get(ContentDraft, draft_id)
    if not d:
        raise HTTPException(404, "Not found")
    pdf = service.simple_pdf_bytes(d.topic, d.body or "")
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{d.topic[:40]}.pdf"'},
    )


@router.get("/drafts/{draft_id}/pptx")
def draft_pptx(_: Auth, draft_id: UUID, db: Session = Depends(get_db)) -> Response:
    d = db.get(ContentDraft, draft_id)
    if not d:
        raise HTTPException(404, "Not found")
    if (d.format or "") != "powerpoint":
        raise HTTPException(400, "Draft format must be powerpoint")
    raw = service.build_pptx_bytes(d.topic, d.body or "")
    return Response(
        content=raw,
        media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        headers={"Content-Disposition": f'attachment; filename="{d.topic[:40]}.pptx"'},
    )


@router.get("/calendar")
def list_calendar(_: Auth, db: Session = Depends(get_db), limit: int = 200) -> dict[str, Any]:
    rows = (
        db.query(ContentCalendarEntry)
        .order_by(ContentCalendarEntry.scheduled_at.asc())
        .limit(min(limit, 500))
        .all()
    )
    return {
        "items": [
            {
                "id": str(e.id),
                "draft_id": str(e.draft_id),
                "platform": e.platform,
                "scheduled_at": e.scheduled_at.isoformat() if e.scheduled_at else None,
                "status": e.status,
                "notes": e.notes,
            }
            for e in rows
        ]
    }


@router.post("/calendar")
def create_calendar_entry(_: Auth, body: CalendarEntryCreate, db: Session = Depends(get_db)) -> dict[str, Any]:
    if not db.get(ContentDraft, body.draft_id):
        raise HTTPException(400, "Draft not found")
    try:
        when = datetime.fromisoformat(body.scheduled_at.replace("Z", "+00:00"))
    except ValueError as e:
        raise HTTPException(400, "Invalid scheduled_at") from e
    e = ContentCalendarEntry(
        draft_id=body.draft_id,
        platform=body.platform,
        scheduled_at=when,
        status=body.status,
        notes=body.notes,
    )
    db.add(e)
    db.commit()
    db.refresh(e)
    return {"id": str(e.id)}


@router.patch("/calendar/{entry_id}")
def patch_calendar_entry(
    _: Auth,
    entry_id: UUID,
    body: CalendarEntryPatch,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    e = db.get(ContentCalendarEntry, entry_id)
    if not e:
        raise HTTPException(404, "Not found")
    if body.scheduled_at is not None:
        try:
            e.scheduled_at = datetime.fromisoformat(body.scheduled_at.replace("Z", "+00:00"))
        except ValueError as err:
            raise HTTPException(400, "Invalid scheduled_at") from err
    if body.status is not None:
        e.status = body.status
    if body.platform is not None:
        e.platform = body.platform
    if body.notes is not None:
        e.notes = body.notes
    e.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(e)
    return {"id": str(e.id)}


@router.delete("/calendar/{entry_id}")
def delete_calendar_entry(_: Auth, entry_id: UUID, db: Session = Depends(get_db)) -> dict[str, Any]:
    e = db.get(ContentCalendarEntry, entry_id)
    if not e:
        raise HTTPException(404, "Not found")
    db.delete(e)
    db.commit()
    return {"ok": True}
