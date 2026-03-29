"""Contact score from APEX M1 spec."""

from datetime import date, datetime, timezone
from typing import Any


def _parse_date(d: str | None) -> date | None:
    if not d:
        return None
    try:
        return date.fromisoformat(d[:10])
    except ValueError:
        return None


def _recency_multiplier(trigger_date: date | None) -> float:
    if not trigger_date:
        return 0.5
    today = datetime.now(timezone.utc).date()
    delta = (today - trigger_date).days
    if delta < 7:
        return 1.0
    if delta <= 30:
        return 0.7
    return 0.3


def calculate_contact_score(
    triggers: list[dict[str, Any]],
    days_since_last_contact: int | None = None,
) -> int:
    weight_map = {"high": 20, "medium": 10, "low": 5}
    score = 0.0
    for t in triggers:
        w = str(t.get("weight", "low")).lower()
        base = weight_map.get(w, 5)
        td = _parse_date(t.get("date"))
        score += base * _recency_multiplier(td)
    score = min(score, 80)
    if days_since_last_contact is not None and days_since_last_contact > 90:
        score -= 10
    return max(0, min(100, round(score)))
