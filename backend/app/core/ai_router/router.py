"""Route AI tasks to primary/fallback providers per APEX_00 spec."""

from __future__ import annotations

import json
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.ai_router import providers
from app.core.config import get_settings
from app.core.runtime_llm import (
    effective_anthropic_key,
    effective_openai_key,
    effective_perplexity_key,
    effective_xai_key,
)
from app.core.db.models.observability import AIDailySpend, AIRequestLog

# task_type -> (primary, fallback, max_tokens)
ROUTING: dict[str, tuple[str, str | None, int]] = {
    "company_research": ("perplexity", "openai", 2000),
    "trigger_analysis": ("perplexity", "openai", 1500),
    "icp_building": ("claude", "openai", 2000),
    "lead_scoring": ("claude", "openai", 500),
    "text_generation": ("claude", "openai", 4000),
    "social_monitoring": ("grok", "perplexity", 1000),
    "image_generation": ("gemini", "openai", 0),
    "content_synthesis": ("claude", "openai", 8000),
    "content_twitter_thread": ("grok", "openai", 2500),
    "deal_scoring": ("claude", "openai", 500),
    "meeting_notes": ("claude", "openai", 3000),
    "summary": ("claude_haiku", "openai", 500),
    "orchestration_decision": ("claude", "openai", 2000),
}

# Rough USD per 1M tokens for cost estimate (placeholder)
COST_PER_1M: dict[str, tuple[float, float]] = {
    "anthropic": (3.0, 15.0),
    "openai": (2.5, 10.0),
    "perplexity": (1.0, 1.0),
    "grok": (2.0, 10.0),
}


def _estimate_cost(provider: str, in_tok: int, out_tok: int) -> Decimal:
    in_m, out_m = COST_PER_1M.get(provider, (1.0, 5.0))
    usd = (in_tok / 1_000_000) * in_m + (out_tok / 1_000_000) * out_m
    return Decimal(str(round(usd, 6)))


def _log_request(
    db: Session | None,
    *,
    task_type: str,
    provider: str,
    model: str | None,
    tokens_in: int,
    tokens_out: int,
    success: bool,
    error: str | None = None,
) -> None:
    if db is None:
        return
    cost = _estimate_cost(provider, tokens_in, tokens_out) if success else Decimal("0")
    log = AIRequestLog(
        task_type=task_type,
        provider=provider,
        model=model,
        tokens_in=tokens_in or None,
        tokens_out=tokens_out or None,
        estimated_cost_usd=cost if success else None,
        success=success,
        error_message=error,
    )
    db.add(log)
    if success and cost > 0:
        today = datetime.now(timezone.utc).date()
        row = db.execute(
            select(AIDailySpend).where(
                AIDailySpend.day == today,
                AIDailySpend.provider == provider,
            )
        ).scalar_one_or_none()
        if row:
            row.total_usd = (row.total_usd or Decimal("0")) + cost
        else:
            db.add(AIDailySpend(day=today, provider=provider, total_usd=cost))
    db.commit()


class AIRouter:
    async def complete_text(
        self,
        task_type: str,
        system: str,
        user: str,
        db: Session | None = None,
    ) -> str:
        primary, fallback, max_tokens = ROUTING.get(
            task_type,
            ("claude", "openai", 4000),
        )
        try:
            if primary == "claude" or primary == "claude_haiku":
                model = "claude-3-5-haiku-20241022" if primary == "claude_haiku" else "claude-3-5-sonnet-20241022"
                text, tin, tout = await providers.anthropic_complete(
                    system, user, max_tokens=max_tokens, model=model
                )
                _log_request(
                    db,
                    task_type=task_type,
                    provider="anthropic",
                    model=model,
                    tokens_in=tin,
                    tokens_out=tout,
                    success=True,
                )
                return text
            if primary == "openai":
                text, tin, tout = await providers.openai_complete(system, user, max_tokens=max_tokens)
                _log_request(
                    db,
                    task_type=task_type,
                    provider="openai",
                    model="gpt-4o",
                    tokens_in=tin,
                    tokens_out=tout,
                    success=True,
                )
                return text
            if primary == "grok":
                prompt = f"{system}\n\n---\n\n{user}"
                text = await providers.grok_complete(prompt, max_tokens=max_tokens)
                tin = max(len(prompt) // 4, 1)
                tout = max(len(text) // 4, 1)
                _log_request(
                    db,
                    task_type=task_type,
                    provider="grok",
                    model="grok-2-latest",
                    tokens_in=tin,
                    tokens_out=tout,
                    success=True,
                )
                return text
        except Exception as e:
            _log_request(
                db,
                task_type=task_type,
                provider=primary,
                model=None,
                tokens_in=0,
                tokens_out=0,
                success=False,
                error=str(e),
            )
            if fallback == "openai":
                try:
                    text, tin, tout = await providers.openai_complete(system, user, max_tokens=max_tokens)
                    _log_request(
                        db,
                        task_type=task_type,
                        provider="openai",
                        model="gpt-4o",
                        tokens_in=tin,
                        tokens_out=tout,
                        success=True,
                    )
                    return text
                except Exception as e2:
                    _log_request(
                        db,
                        task_type=task_type,
                        provider="openai",
                        model="gpt-4o",
                        tokens_in=0,
                        tokens_out=0,
                        success=False,
                        error=str(e2),
                    )
        # Mock / no keys
        return await self._mock_or_raise(task_type, {"prompt": user}, db)

    async def research_prompt(
        self,
        task_type: str,
        prompt: str,
        db: Session | None = None,
    ) -> str:
        primary, fallback, max_tokens = ROUTING.get(
            task_type,
            ("perplexity", "openai", 2000),
        )
        try:
            if primary == "perplexity":
                text = await providers.perplexity_complete(prompt, max_tokens=max_tokens)
                _log_request(
                    db,
                    task_type=task_type,
                    provider="perplexity",
                    model="sonar",
                    tokens_in=len(prompt) // 4,
                    tokens_out=len(text) // 4,
                    success=True,
                )
                return text
            if primary == "grok":
                text = await providers.grok_complete(prompt, max_tokens=max_tokens)
                _log_request(
                    db,
                    task_type=task_type,
                    provider="grok",
                    model="grok-2-latest",
                    tokens_in=len(prompt) // 4,
                    tokens_out=len(text) // 4,
                    success=True,
                )
                return text
        except Exception as e:
            _log_request(
                db,
                task_type=task_type,
                provider=primary,
                model=None,
                tokens_in=0,
                tokens_out=0,
                success=False,
                error=str(e),
            )
        if fallback == "openai":
            try:
                sys = "You are a research assistant. Answer with factual, concise bullet points."
                text, tin, tout = await providers.openai_complete(sys, prompt, max_tokens=max_tokens)
                _log_request(
                    db,
                    task_type=task_type,
                    provider="openai",
                    model="gpt-4o",
                    tokens_in=tin,
                    tokens_out=tout,
                    success=True,
                )
                return text
            except Exception as e2:
                _log_request(
                    db,
                    task_type=task_type,
                    provider="openai",
                    model="gpt-4o",
                    tokens_in=0,
                    tokens_out=0,
                    success=False,
                    error=str(e2),
                )
        return await self._mock_or_raise(task_type, {"prompt": prompt}, db)

    async def _mock_or_raise(self, task_type: str, payload: dict[str, Any], db: Session | None) -> str:
        settings = get_settings()
        if (
            effective_anthropic_key(settings.anthropic_api_key)
            or effective_openai_key(settings.openai_api_key)
            or effective_perplexity_key(settings.perplexity_api_key)
            or effective_xai_key(settings.xai_api_key)
        ):
            return json.dumps({"error": "All configured providers failed", "task_type": task_type})
        text = providers.mock_completion(task_type, payload)
        _log_request(
            db,
            task_type=task_type,
            provider="mock",
            model="mock",
            tokens_in=0,
            tokens_out=0,
            success=True,
        )
        return text


def get_daily_spend_total(db: Session, day: date | None = None) -> Decimal:
    d = day or datetime.now(timezone.utc).date()
    rows = db.execute(select(AIDailySpend).where(AIDailySpend.day == d)).scalars().all()
    return sum((r.total_usd for r in rows), Decimal("0"))
