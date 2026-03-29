"""M6 — LangGraph orchestrator with LLM planning (fallback to static plan)."""

from __future__ import annotations

import json
import logging
from typing import Any, TypedDict

from langgraph.graph import END, StateGraph

log = logging.getLogger(__name__)


class AutopilotState(TypedDict, total=False):
    goals: dict[str, Any]
    state_summary: str
    daily_plan: str
    decisions: list[dict[str, Any]]


def _summarize(state: AutopilotState) -> AutopilotState:
    g = state.get("goals") or {}
    live = g.get("live_state") or {}
    parts = [
        f"open_deals={live.get('open_deals')}",
        f"pipeline_value_usd={live.get('pipeline_value_usd')}",
        f"trending_24h={live.get('trending_companies_24h')}",
        f"outreach_reply_rate={live.get('outreach_reply_rate')}",
        f"pending_outreach={live.get('outreach_pending_queue')}",
        f"autopilot_pending_tasks={live.get('autopilot_pending_tasks')}",
        f"committed_value_usd={live.get('committed_value_usd')}",
        f"win_rate_30d={live.get('win_rate_30d')}",
    ]
    return {
        "state_summary": " | ".join(parts) + f" | goals_keys={list(g.keys())}",
    }


def _plan_with_llm(state: AutopilotState) -> AutopilotState:
    """Attempt LLM-powered planning; fall back to static plan on any error."""
    summary = state.get("state_summary", "")
    goals = state.get("goals") or {}
    live = goals.get("live_state") or {}

    try:
        from app.core.ai_router.router import AIRouter
        from app.core.db.session import SessionLocal

        router = AIRouter()
        db = SessionLocal()
        try:
            import asyncio

            system = """You are a marketing automation orchestrator.
Given current metrics, output ONLY valid JSON with two keys:
- "daily_plan" (string): 3-5 prioritized action items for today
- "decisions" (array of {"action": str, "reason": str}): specific decisions

Focus on: which modules to run (Intelligence, Outreach, Pipeline, Content),
what data-driven priorities to set, and any alerts.
Be concise and actionable."""

            user = f"""Current state:
{summary}

Business goals (from config): {json.dumps({k: v for k, v in goals.items() if k != 'live_state'}, default=str)[:1500]}

Trending companies (24h): {live.get('trending_companies_24h', 0)}
Outreach reply rate: {live.get('outreach_reply_rate')}
Pipeline value: ${live.get('pipeline_value_usd', 0):,.0f}
Open deals: {live.get('open_deals', 0)}
Pending tasks: {live.get('autopilot_pending_tasks', 0)}

Generate today's optimized action plan as JSON."""

            raw = asyncio.get_event_loop().run_until_complete(
                router.complete_text("text_generation", system, user, db)
            )
            import re

            m = re.search(r"```(?:json)?\s*([\s\S]*?)```", raw.strip())
            js = m.group(1).strip() if m else raw.strip()
            data = json.loads(js)
            return {
                "daily_plan": data.get("daily_plan", raw[:800]),
                "decisions": data.get("decisions", []),
            }
        finally:
            db.close()
    except Exception:
        log.info("LLM planning unavailable, using static fallback", exc_info=True)
        return _plan_static(state)


def _plan_static(state: AutopilotState) -> AutopilotState:
    """Deterministic fallback when LLM is not available."""
    summary = state.get("state_summary", "")
    return {
        "daily_plan": (
            "Morning cycle: (1) Refresh intelligence for pipeline companies if trending signals exist. "
            "(2) Queue outreach for high-priority leads. "
            "(3) Review stale deals and update next steps. "
            f"State: {summary[:400]}"
        ),
        "decisions": [
            {"action": "intelligence_refresh", "reason": "align with M1 triggers"},
            {"action": "outreach_queue", "reason": "drain pending messages"},
            {"action": "pipeline_review", "reason": "open deals and forecast"},
        ],
    }


def build_graph():
    g = StateGraph(AutopilotState)
    g.add_node("summarize", _summarize)
    g.add_node("plan", _plan_with_llm)
    g.set_entry_point("summarize")
    g.add_edge("summarize", "plan")
    g.add_edge("plan", END)
    return g.compile()


compiled_graph = build_graph()


def run_daily_cycle(goals: dict[str, Any] | None) -> dict[str, Any]:
    result = compiled_graph.invoke({"goals": goals or {}})
    return dict(result)
