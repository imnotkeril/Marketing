"""LLM provider adapters — thin wrappers for AI Router."""

from __future__ import annotations

import json
from typing import Any

import httpx

from app.core.config import get_settings
from app.core.runtime_llm import (
    effective_anthropic_key,
    effective_openai_key,
    effective_perplexity_key,
    effective_xai_key,
)


class ModelUnavailableError(Exception):
    pass


async def perplexity_complete(prompt: str, max_tokens: int = 2000) -> str:
    settings = get_settings()
    key = effective_perplexity_key(settings.perplexity_api_key)
    if not key:
        raise ModelUnavailableError("Perplexity API key not configured")
    async with httpx.AsyncClient(timeout=120.0) as client:
        r = await client.post(
            "https://api.perplexity.ai/chat/completions",
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            json={
                "model": "sonar",
                "messages": [{"role": "user", "content": prompt}],
                "max_tokens": max_tokens,
            },
        )
        r.raise_for_status()
        data = r.json()
        return data["choices"][0]["message"]["content"]


async def anthropic_complete(
    system: str,
    user: str,
    max_tokens: int = 4096,
    model: str = "claude-3-5-sonnet-20241022",
) -> tuple[str, int, int]:
    settings = get_settings()
    ak = effective_anthropic_key(settings.anthropic_api_key)
    if not ak:
        raise ModelUnavailableError("Anthropic API key not configured")
    from anthropic import AsyncAnthropic

    client = AsyncAnthropic(api_key=ak)
    msg = await client.messages.create(
        model=model,
        max_tokens=max_tokens,
        system=system,
        messages=[{"role": "user", "content": user}],
    )
    text = ""
    for block in msg.content:
        if hasattr(block, "text"):
            text += block.text
    in_tok = getattr(msg.usage, "input_tokens", 0) or 0
    out_tok = getattr(msg.usage, "output_tokens", 0) or 0
    return text, in_tok, out_tok


async def openai_complete(system: str, user: str, max_tokens: int = 4096) -> tuple[str, int, int]:
    settings = get_settings()
    ok = effective_openai_key(settings.openai_api_key)
    if not ok:
        raise ModelUnavailableError("OpenAI API key not configured")
    from openai import AsyncOpenAI

    client = AsyncOpenAI(api_key=ok)
    resp = await client.chat.completions.create(
        model="gpt-4o",
        max_tokens=max_tokens,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    )
    choice = resp.choices[0]
    text = choice.message.content or ""
    usage = resp.usage
    return text, (usage.prompt_tokens if usage else 0), (usage.completion_tokens if usage else 0)


async def grok_complete(prompt: str, max_tokens: int = 1000) -> str:
    settings = get_settings()
    key = effective_xai_key(settings.xai_api_key)
    if not key:
        raise ModelUnavailableError("xAI API key not configured")
    async with httpx.AsyncClient(timeout=120.0) as client:
        r = await client.post(
            "https://api.x.ai/v1/chat/completions",
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            json={
                "model": "grok-2-latest",
                "messages": [{"role": "user", "content": prompt}],
                "max_tokens": max_tokens,
            },
        )
        r.raise_for_status()
        data = r.json()
        return data["choices"][0]["message"]["content"]


def mock_completion(task_type: str, payload: dict[str, Any]) -> str:
    """Deterministic placeholder when no API keys (local dev)."""
    if task_type == "content_synthesis":
        prompt = payload.get("prompt") or ""
        return (
            "[Mock synthesis] No LLM keys on the server. "
            "Set OPENAI_API_KEY / ANTHROPIC_API_KEY in .env, or paste keys in the app "
            "(Connection settings) if APEX_ALLOW_RUNTIME_LLM_KEYS is enabled.\n\n"
            f"Source material length: {len(prompt)} characters."
        )
    if task_type == "content_twitter_thread":
        return (
            "[Mock X thread]\n1/ Example tweet one\n2/ Example tweet two\n"
            "HASHTAGS: #mock #apex"
        )
    company = payload.get("company") or payload.get("company_name") or "Example Corp"
    return json.dumps(
        {
            "mock": True,
            "task_type": task_type,
            "summary": f"Mock research for {company}: strong growth signals in Q1.",
            "triggers": [
                {
                    "type": "hiring",
                    "title": "Mock: hiring SDR team",
                    "date": "2025-03-01",
                    "weight": "medium",
                    "source": "mock",
                }
            ],
            "key_people": [],
            "recent_news": [],
            "funding_info": {},
            "social_mentions": [],
        }
    )
