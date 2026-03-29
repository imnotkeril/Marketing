"""M4 Content Engine — sources, ingest, synthesis (formats per TZ v2)."""

from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone
from io import BytesIO
from typing import Any
from urllib.parse import urlparse

import feedparser
import httpx
from sqlalchemy.orm import Session

from app.core.ai_router.router import AIRouter
from app.core.db.models.content import ContentDraft, ContentSource, RawPost
from app.modules.content.formats import (
    TWITTER_THREAD_FORMAT,
    synthesis_system_user,
    video_generation_prompt,
)

router_ai = AIRouter()


def is_telegram_public_url(url: str) -> bool:
    try:
        u = urlparse((url or "").strip())
        host = (u.netloc or "").lower().split(":")[0]
    except Exception:
        return False
    return host == "t.me" or host.endswith(".t.me") or host == "telegram.me" or host.endswith(".telegram.me")


def telegram_public_url_help() -> str:
    return (
        "Telegram URLs (t.me / telegram.me) are not supported as Web sources: HTTP only returns the public "
        "landing/about page, not channel messages. Add an RSS feed (e.g. via RSSHub) as an RSS source, or "
        "integrate Telethon/MTProto per TZ."
    )


def _strip_html(html: str) -> str:
    t = re.sub(r"<script[\s\S]*?</script>", " ", html, flags=re.I)
    t = re.sub(r"<style[\s\S]*?</style>", " ", t, flags=re.I)
    t = re.sub(r"<[^>]+>", " ", t)
    t = re.sub(r"\s+", " ", t)
    return t.strip()


BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
)


def _extract_readable_text(html: str, url: str) -> str | None:
    """Prefer main article text (Medium/Substack/etc.) over raw HTML strip."""
    try:
        import trafilatura

        text = trafilatura.extract(
            html,
            url=url,
            include_comments=False,
            include_tables=True,
        )
        if text and len(text.strip()) >= 120:
            return text.strip()[:50000]
    except Exception:
        pass
    return None


def _looks_like_nav_only(text: str) -> bool:
    """Heuristic: navigation/shell, not article body."""
    sample = (text[:3500] or "").lower()
    noise = ("subscribe", "sign in", "sign up", "privacy policy", "cookie settings")
    hits = sum(sample.count(n) for n in noise)
    return hits >= 5 and len(text) < 4000


def _url_fetch_warnings(url: str, text: str) -> str | None:
    parts: list[str] = []
    try:
        u = urlparse((url or "").strip())
        host = (u.netloc or "").lower().split(":")[0]
        path = u.path or ""
    except Exception:
        return None

    if "substack.com" in host and "/p/" not in path:
        parts.append(
            "This URL looks like a Substack home/profile, not a single post. "
            "Use a post URL containing /p/, or add RSS: https://<yourpub>.substack.com/feed"
        )
    if "medium.com" in host and "/p/" not in path and "/tag/" not in path:
        if "/@" in path or path.rstrip("/").count("/") <= 1:
            parts.append(
                "Medium home/profile pages often return only navigation text. "
                "Use the full article URL (open the post and copy from the address bar)."
            )

    if _looks_like_nav_only(text):
        parts.append(
            "Extracted text looks like site chrome/navigation. "
            "Try a direct article URL, an RSS feed, or paste the text manually."
        )

    return " ".join(parts) if parts else None


def _gather_source_text(db: Session, raw_post_ids: list[uuid.UUID], manual_context: str | None) -> str:
    chunks: list[str] = []
    for pid in raw_post_ids:
        p = db.get(RawPost, pid)
        if p:
            chunks.append(p.raw_text[:4000])
    if manual_context and manual_context.strip():
        chunks.append("--- Manual theme / notes ---\n" + manual_context.strip()[:8000])
    return "\n---\n".join(chunks)


def ingest_rss(db: Session, source_id: uuid.UUID, limit: int = 50) -> dict[str, Any]:
    src = db.get(ContentSource, source_id)
    if not src or not src.config:
        raise ValueError("Invalid source")
    url = (src.config or {}).get("url")
    if not url:
        raise ValueError("Missing rss url in config")
    parsed = feedparser.parse(url)
    entries = list(getattr(parsed, "entries", None) or [])
    http_status = getattr(parsed, "status", None)
    bozo = bool(getattr(parsed, "bozo", False))
    bozo_exc = getattr(parsed, "bozo_exception", None)
    bozo_message = str(bozo_exc) if bozo_exc else None
    feed_title = None
    if parsed.get("feed"):
        feed_title = getattr(parsed.feed, "title", None)

    hint: str | None = None
    if not entries:
        if http_status is not None and http_status != 200:
            hint = f"HTTP {http_status} when fetching the feed from the server. Check the URL and network from the backend container/host."
        elif bozo:
            hint = "Feed failed to parse (invalid XML, HTML error page, or TLS issue). Open the URL in a browser and ensure it returns RSS/Atom XML."
        else:
            hint = "No entries returned. The URL may not be RSS, or the feed is empty."

    n = 0
    for entry in entries[:limit]:
        title = entry.get("title", "")
        summary = entry.get("summary", entry.get("description", ""))
        text = f"{title}\n{summary}"
        link = entry.get("link")
        published = entry.get("published_parsed") or entry.get("updated_parsed")
        if published:
            post_date = datetime(*published[:6], tzinfo=timezone.utc)
        else:
            post_date = datetime.now(timezone.utc)
        rp = RawPost(
            source="rss",
            source_id=src.name,
            source_url=link,
            raw_text=text[:50000],
            post_date=post_date,
            status="new",
        )
        db.add(rp)
        n += 1

    now = datetime.now(timezone.utc)
    src.last_fetched_at = now
    src.total_posts_fetched = (src.total_posts_fetched or 0) + n
    db.commit()
    db.refresh(src)

    return {
        "ingested": n,
        "entries_in_feed": len(entries),
        "http_status": http_status,
        "bozo": bozo,
        "bozo_message": bozo_message,
        "feed_title": feed_title,
        "hint": hint,
    }


async def _fetch_web_page_plain_text(url: str) -> tuple[str, int, str | None]:
    u = (url or "").strip()
    try:
        host = urlparse(u).netloc.lower().split(":")[0]
    except Exception:
        host = ""
    if host in (
        "x.com",
        "www.x.com",
        "twitter.com",
        "www.twitter.com",
        "mobile.twitter.com",
    ):
        raise ValueError(
            "X/Twitter cannot be imported via plain HTTP: the timeline is loaded with JavaScript "
            "and requires the X API or a third-party RSS/export. Paste the tweet text manually, "
            "or add an RSS source if one exists for that account."
        )

    headers = {
        "User-Agent": BROWSER_UA,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9,ru;q=0.8",
    }
    async with httpx.AsyncClient(timeout=45.0, follow_redirects=True) as client:
        r = await client.get(u, headers=headers)
        r.raise_for_status()
        html = r.text

    extracted = _extract_readable_text(html, u)
    if extracted:
        body = extracted
    else:
        body = _strip_html(html)[:50000]

    warn = _url_fetch_warnings(u, body)
    return body, r.status_code, warn


async def ingest_web(db: Session, source_id: uuid.UUID) -> dict[str, Any]:
    """Fetch a single web page into one RawPost (M4 web source; not full crawl4ai)."""
    src = db.get(ContentSource, source_id)
    if not src or src.source_type != "web":
        raise ValueError("Invalid web source")
    url = ((src.config or {}).get("url") or "").strip()
    if not url:
        raise ValueError("Missing url in config")
    if is_telegram_public_url(url):
        raise ValueError(telegram_public_url_help())
    text, status_code, fetch_warn = await _fetch_web_page_plain_text(url)
    if len(text) < 80:
        raise ValueError("Page body too short after stripping HTML (blocked or empty)")
    rp = RawPost(
        source="web",
        source_id=src.name,
        source_url=url,
        raw_text=text,
        post_date=datetime.now(timezone.utc),
        status="new",
    )
    db.add(rp)
    now = datetime.now(timezone.utc)
    src.last_fetched_at = now
    src.total_posts_fetched = (src.total_posts_fetched or 0) + 1
    db.commit()
    db.refresh(src)
    return {
        "ingested": 1,
        "entries_in_feed": 1,
        "http_status": status_code,
        "bozo": False,
        "bozo_message": None,
        "feed_title": url,
        "hint": fetch_warn,
    }


async def create_raw_post_from_url(db: Session, url: str, label: str) -> tuple[RawPost, str | None]:
    u = (url or "").strip()
    if not u:
        raise ValueError("URL is required")
    if is_telegram_public_url(u):
        raise ValueError(telegram_public_url_help())
    text, _, fetch_warn = await _fetch_web_page_plain_text(u)
    if len(text) < 80:
        raise ValueError("Page body too short after stripping HTML (blocked or empty)")
    rp = RawPost(
        source="url_fetch",
        source_id=(label or "imported-url").strip()[:200] or "imported-url",
        source_url=u,
        raw_text=text,
        post_date=datetime.now(timezone.utc),
        status="new",
    )
    db.add(rp)
    db.commit()
    db.refresh(rp)
    return rp, fetch_warn


async def ai_generate_template_instructions(
    db: Session,
    description: str,
    target_platform: str,
    language: str,
) -> str:
    system = (
        "You are an expert content marketing strategist. "
        "The user will describe the kind of content they want. "
        "Generate a detailed, reusable writing-style prompt/template that an AI will follow "
        "when creating articles or posts. Include: tone of voice, structure, paragraph style, "
        "opening hook approach, CTA style, word count guidance, do's and don'ts. "
        "Output the template as plain text instructions (no JSON, no markdown code fences)."
    )
    user = (
        f"Description: {description}\n"
        f"Target platform: {target_platform}\n"
        f"Language: {language}\n\n"
        "Generate the writing-style template/prompt."
    )
    return await router_ai.complete_text("content_synthesis", system, user, db)


def _task_type_for_format(output_format: str) -> str:
    if output_format == TWITTER_THREAD_FORMAT:
        return "content_twitter_thread"
    return "content_synthesis"


async def synthesize_draft(
    db: Session,
    topic: str,
    raw_post_ids: list[uuid.UUID],
    output_format: str,
    *,
    language: str = "en",
    manual_context: str | None = None,
    style_instructions: str | None = None,
    consume_posts: bool = True,
) -> ContentDraft:
    block = _gather_source_text(db, raw_post_ids, manual_context)
    system, user = synthesis_system_user(output_format, topic=topic, sources_text=block, language=language)
    if style_instructions and style_instructions.strip():
        system = system + "\n\n--- Writing style / voice (preset) ---\n" + style_instructions.strip()
    task_type = _task_type_for_format(output_format)
    body = await router_ai.complete_text(task_type, system, user, db)

    draft = ContentDraft(
        topic=topic,
        source_post_ids=raw_post_ids or None,
        body=body,
        format=output_format,
        status="draft",
        language=language,
    )

    if output_format == "image_plan":
        try:
            m = re.search(r"\{[\s\S]*\}", body)
            js = m.group(0) if m else body.strip()
            plan = json.loads(js)
            draft.generated_images = [plan] if isinstance(plan, dict) else plan
        except (json.JSONDecodeError, AttributeError):
            draft.meta = {"image_plan_raw": body[:8000]}

    db.add(draft)
    db.flush()

    if consume_posts:
        for pid in raw_post_ids:
            p = db.get(RawPost, pid)
            if p:
                p.used_in_draft_id = draft.id
                p.status = "used"

    db.commit()
    db.refresh(draft)
    return draft


async def synthesize_batch(
    db: Session,
    topic: str,
    raw_post_ids: list[uuid.UUID],
    formats: list[str],
    *,
    language: str = "en",
    manual_context: str | None = None,
    style_instructions: str | None = None,
) -> list[ContentDraft]:
    out: list[ContentDraft] = []
    for i, fmt in enumerate(formats):
        last = i == len(formats) - 1
        d = await synthesize_draft(
            db,
            topic,
            raw_post_ids,
            fmt.strip(),
            language=language,
            manual_context=manual_context,
            style_instructions=style_instructions,
            consume_posts=last,
        )
        out.append(d)
    return out


async def analyze_raw_post(db: Session, post_id: uuid.UUID) -> RawPost:
    rp = db.get(RawPost, post_id)
    if not rp:
        raise ValueError("Not found")
    system = "Return JSON only: {\"summary\": string, \"tags\": string[]}"
    user = rp.raw_text[:12000]
    text = await router_ai.complete_text("summary", system, user, db)

    try:
        m = re.search(r"```(?:json)?\s*([\s\S]*?)```", text.strip())
        js = m.group(1).strip() if m else text.strip()
        data = json.loads(js)
        rp.summary = data.get("summary", "")[:2000]
        rp.tags = data.get("tags") or []
    except (json.JSONDecodeError, AttributeError):
        rp.summary = text[:500]
        rp.tags = []
    rp.status = "analyzed"
    rp.analyzed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(rp)
    return rp


def _duration_map(video_format: str) -> int:
    return {"shorts": 60, "short": 600, "medium": 900, "long": 1800}.get(video_format, 60)


async def generate_video_for_draft(
    db: Session,
    draft_id: uuid.UUID,
    *,
    video_format: str,
    video_style: str,
    language: str,
    generate_idea: bool,
    generate_script: bool,
    regenerate_hook_only: bool,
) -> ContentDraft:
    d = db.get(ContentDraft, draft_id)
    if not d:
        raise ValueError("Draft not found")
    source_content = (d.body or d.topic)[:12000]
    duration = _duration_map(video_format)
    platform = {
        "shorts": "Shorts/Reels",
        "short": "YouTube ≤10m",
        "medium": "YouTube ≤15m",
        "long": "YouTube ≤30m",
    }.get(video_format, "Shorts/Reels")

    d.video_format = video_format
    d.video_style = video_style
    d.video_duration_seconds = duration

    if generate_idea and not regenerate_hook_only:
        sys_i, usr_i = video_generation_prompt(
            topic=d.topic,
            source_content=source_content,
            platform=platform,
            duration_seconds=duration,
            style=video_style,
            language=language,
            script_not_idea=False,
        )
        idea_text = await router_ai.complete_text("content_synthesis", sys_i, usr_i, db)
        d.video_idea = {"text": idea_text, "generated_at": datetime.now(timezone.utc).isoformat()}

    if generate_script:
        sys_s, usr_s = video_generation_prompt(
            topic=d.topic,
            source_content=source_content,
            platform=platform,
            duration_seconds=duration,
            style=video_style,
            language=language,
            script_not_idea=True,
        )
        if regenerate_hook_only:
            usr_s += "\nRegenerate ONLY the hook and first 2 frames; keep the rest marked [UNCHANGED]."
        script = await router_ai.complete_text("content_synthesis", sys_s, usr_s, db)
        d.video_script = script

    d.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(d)
    return d


def build_pptx_bytes(title: str, body: str) -> bytes:
    """Parse JSON slide spec from draft body (format=powerpoint)."""
    from pptx import Presentation
    from pptx.util import Pt

    prs = Presentation()
    title_layout = prs.slide_layouts[0]
    bullet_layout = prs.slide_layouts[1]

    try:
        m = re.search(r"\{[\s\S]*\}", body)
        data = json.loads(m.group(0) if m else body)
    except json.JSONDecodeError:
        data = {"title": title, "slides": [{"type": "content", "title": "Content", "bullets": [body[:500]]}]}

    slides_spec = data.get("slides") or []
    tslide = prs.slides.add_slide(title_layout)
    tslide.shapes.title.text = data.get("title") or title
    try:
        if len(tslide.placeholders) > 1:
            tslide.placeholders[1].text = "APEX Content Engine"
    except Exception:
        pass

    for spec in slides_spec[:24]:
        slide = prs.slides.add_slide(bullet_layout)
        slide.shapes.title.text = str(spec.get("title") or "Slide")
        tf = slide.shapes.placeholders[1].text_frame
        bullets = spec.get("bullets") or []
        if not bullets and spec.get("subtitle"):
            bullets = [str(spec["subtitle"])]
        if not bullets:
            bullets = [str(spec.get("speaker_notes") or "—")]
        tf.text = str(bullets[0])[:500]
        for b in bullets[1:8]:
            p = tf.add_paragraph()
            p.text = str(b)[:500]
            p.level = 0
            p.font.size = Pt(18)

    buf = BytesIO()
    prs.save(buf)
    return buf.getvalue()


def simple_pdf_bytes(title: str, body: str) -> bytes:
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas

    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    c.setTitle(title[:60])
    y = 750
    c.setFont("Helvetica-Bold", 14)
    c.drawString(72, y, title[:80])
    y -= 28
    c.setFont("Helvetica", 10)
    for line in body.split("\n"):
        line = line.strip()
        if not line:
            y -= 12
            continue
        wrapped = [line[i : i + 95] for i in range(0, len(line), 95)] or [""]
        for w in wrapped:
            if y < 72:
                c.showPage()
                c.setFont("Helvetica", 10)
                y = 750
            c.drawString(72, y, w[:100])
            y -= 14
    c.save()
    return buf.getvalue()
