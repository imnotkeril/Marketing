"""M4 v2 output formats — system prompts aligned with APEX_M4_Content_Engine_v2.md."""

from __future__ import annotations

# Keys used in API / DB `content_drafts.format`
OUTPUT_FORMATS: list[tuple[str, str]] = [
    ("telegram_post", "Telegram post (≤4096 chars, emoji ok)"),
    ("twitter_thread", "Twitter/X thread (numbered tweets + hashtags)"),
    ("linkedin_post", "LinkedIn post (professional, ≤1300 chars)"),
    ("linkedin_article", "LinkedIn article (2000–5000 words)"),
    ("email_newsletter", "Email newsletter (HTML sections outline)"),
    ("pdf_report", "PDF report (structured sections for layout)"),
    ("powerpoint", "PowerPoint (JSON slide deck spec)"),
    ("image_plan", "Image brief for Imagen/DALL·E (visual concept + prompts)"),
    ("video_idea", "Video idea (hook, structure, CTA, hashtags)"),
    ("video_script", "Video script (per-frame timing, voice, on-screen text)"),
    ("blog_outline", "Blog outline (headings + bullets)"),
]

# Formats that use Grok-first routing (trends / X tone) — see ai_router ROUTING
TWITTER_THREAD_FORMAT = "twitter_thread"


def lang_line(language: str) -> str:
    lg = (language or "en").lower()
    if lg == "ru":
        return "Write in Russian unless the source material is English-only technical terms."
    if lg in ("both", "ru_en", "en_ru"):
        return "Produce two clearly labeled sections: EN: ... then RU: ..."
    return "Write in clear English."


def synthesis_system_user(
    output_format: str,
    *,
    topic: str,
    sources_text: str,
    language: str = "en",
) -> tuple[str, str]:
    """Return (system, user) for Claude/OpenAI/Grok content synthesis."""
    lang = lang_line(language)
    src = sources_text.strip() or "(No ingested sources — rely on the topic only.)"

    if output_format == "telegram_post":
        system = (
            "You are a Telegram editor. Output plain text only. "
            "Use short paragraphs, optional emoji, no markdown code fences. "
            f"{lang}"
        )
        user = f"Topic: {topic}\n\nSource material:\n{src}\n\nRequirements: max 4096 characters, engaging hook, CTA at end."
        return system, user

    if output_format == TWITTER_THREAD_FORMAT:
        system = (
            "You write Twitter/X threads. Output plain text only. "
            "Number tweets as 1/, 2/, 3/ ... Each tweet ≤280 characters. "
            "End with a line HASHTAGS: #tag1 #tag2. "
            "Use timely, platform-native tone. "
            f"{lang}"
        )
        user = f"Topic: {topic}\n\nSource material:\n{src}\n\nCreate a thread of 5–8 tweets."
        return system, user

    if output_format == "linkedin_post":
        system = (
            "You write LinkedIn posts for B2B. Professional, specific, no fluff. Plain text only. "
            f"{lang}"
        )
        user = f"Topic: {topic}\n\nSource material:\n{src}\n\nMax ~1300 characters. Strong hook, 3–5 short paragraphs, one CTA."
        return system, user

    if output_format == "linkedin_article":
        system = (
            "You write long-form LinkedIn articles. Plain text with clear headings as lines starting with ## . "
            f"{lang}"
        )
        user = f"Topic: {topic}\n\nSource material:\n{src}\n\nTarget 2000–5000 words. Include intro, 3–5 sections, conclusion."
        return system, user

    if output_format == "email_newsletter":
        system = (
            "You draft an email newsletter as structured plain text sections: "
            "SUBJECT:, PREHEADER:, then sections HERO:, SECTION1:, SECTION2:, FOOTER:. "
            "Describe where images would go with [IMAGE: description]. "
            f"{lang}"
        )
        user = f"Topic: {topic}\n\nSource material:\n{src}"
        return system, user

    if output_format == "pdf_report":
        system = (
            "You produce content for a PDF report. Output plain text with explicit structure:\n"
            "COVER: title, date, author placeholder\nEXEC_SUMMARY: ...\n"
            "Then H1/H2 style lines (# Main, ## Sub) and paragraphs. "
            "Include TABLES: as markdown tables where useful. SOURCES: bullet URLs from material.\n"
            f"{lang}"
        )
        user = f"Topic: {topic}\n\nSource material:\n{src}"
        return system, user

    if output_format == "powerpoint":
        system = (
            "Output a single JSON object only (no markdown fence). Schema:\n"
            '{"title": str, "slides": ['
            '{"type":"title|agenda|content|data|image|summary|cta", "title": str, '
            '"subtitle": str|null, "bullets": [str], "speaker_notes": str|null, '
            '"image_placeholder": str|null}]}\n'
            "8–12 slides. "
            f"{lang}"
        )
        user = f"Topic: {topic}\n\nSource material:\n{src}"
        return system, user

    if output_format == "image_plan":
        system = (
            "You are an art director. Output JSON only (no markdown): "
            '{"style":"professional|infographic|abstract|photorealistic|flat_illustration",'
            '"visual_concept": str, "imagen_prompt": str, "negative_prompt": str, '
            '"aspect":"1024x1024|1024x768|768x1024"}\n'
            "Negative prompt must include: no text, no logos, no watermarks, no recognizable people. "
            f"{lang}"
        )
        user = f"Topic: {topic}\n\nSource material:\n{src}"
        return system, user

    if output_format == "video_idea":
        system = (
            "You create short-form video concepts. Plain text, structured with lines: "
            "HOOK:, STRUCTURE (numbered segments with second ranges), STYLE:, HASHTAGS:. "
            f"{lang}"
        )
        user = f"Topic: {topic}\n\nSource material:\n{src}\n\nTarget Shorts/Reels ~60s unless topic implies longer."
        return system, user

    if output_format == "video_script":
        system = (
            "You write a detailed video script. Plain text. Each block:\n"
            "FRAME N [start-end]\nAction: ...\nOn-screen text: ...\nVoice: ...\n"
            "First 3 seconds must be scroll-stopping hook. CTA in last 10%. "
            f"{lang}"
        )
        user = f"Topic: {topic}\n\nSource material:\n{src}"
        return system, user

    # default / blog_outline
    system = f"You are a content editor. Produce structured outline with ## headings and bullets. {lang}"
    user = f"Topic: {topic}\n\nSource material:\n{src}"
    return system, user


def video_generation_prompt(
    *,
    topic: str,
    source_content: str,
    platform: str,
    duration_seconds: int,
    style: str,
    language: str,
    script_not_idea: bool,
) -> tuple[str, str]:
    lang = lang_line(language)
    if script_not_idea:
        system = (
            "Create a video script with per-frame timing as specified in the user instructions. "
            f"{lang}"
        )
        user = f"""Create a video script for {platform} format.

TOPIC: {topic}
LENGTH: ~{duration_seconds} seconds
STYLE: {style}

Source content:
{source_content}

Requirements:
1. First 3 seconds — scroll-stopping hook
2. Each frame: [timecode] Action | On-screen text | Voice
3. Concrete facts/examples, not vague advice
4. CTA in last 10%
5. Subtitle bullets per segment
"""
        return system, user

    system = "You create concise video concepts for social. Plain text structure. " + lang
    user = f"""Video IDEA (not full script) for {platform}, ~{duration_seconds}s, style {style}.

TOPIC: {topic}

Source:
{source_content}

Include: HOOK line, segment timeline, STYLE, HASHTAGS."""
    return system, user
