"""Simple in-process + Redis pub/sub event bus for M6 hooks."""

from __future__ import annotations

import json
import logging
from collections import defaultdict
from typing import Any, Awaitable, Callable, Coroutine

import redis

from app.core.config import get_settings

log = logging.getLogger(__name__)

Handler = Callable[[dict[str, Any]], Coroutine[Any, Any, None]]

_subscribers: dict[str, list[Handler]] = defaultdict(list)


def subscribe(event_type: str, handler: Handler) -> None:
    _subscribers[event_type].append(handler)


async def publish(event_type: str, payload: dict[str, Any]) -> None:
    for h in list(_subscribers.get(event_type, [])):
        try:
            await h(payload)
        except Exception as e:
            log.exception("event handler failed: %s %s", event_type, e)
    try:
        r = redis.from_url(get_settings().redis_url, decode_responses=True)
        r.publish(f"apex:events:{event_type}", json.dumps(payload, default=str))
    except redis.RedisError:
        pass


# Example subscription map (orchestrator plugs in later)
EVENT_SUBSCRIPTIONS: dict[str, list[str]] = {
    "trigger.high_priority": ["outreach", "pipeline", "orchestrator"],
    "deal.stage_changed": ["content", "orchestrator"],
    "campaign.performance_drop": ["budget", "ab_test"],
    "content.quality_failed": ["human_gate"],
    "budget.threshold_reached": ["circuit_breaker", "notify"],
}
