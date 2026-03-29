import hashlib
import json
from typing import Any

import redis

from app.core.config import get_settings


def _client() -> redis.Redis:
    return redis.from_url(get_settings().redis_url, decode_responses=True)


def intelligence_cache_key(company_name: str, domain: str | None) -> str:
    raw = f"{company_name.lower().strip()}|{(domain or '').lower().strip()}"
    h = hashlib.sha256(raw.encode()).hexdigest()[:32]
    return f"intelligence:{h}"


def get_cached_intelligence(company_name: str, domain: str | None) -> dict[str, Any] | None:
    try:
        r = _client()
        key = intelligence_cache_key(company_name, domain)
        data = r.get(key)
        if data:
            return json.loads(data)
    except redis.RedisError:
        pass
    return None


def set_cached_intelligence(
    company_name: str,
    domain: str | None,
    payload: dict[str, Any],
    ttl_seconds: int | None = None,
) -> None:
    try:
        r = _client()
        key = intelligence_cache_key(company_name, domain)
        ttl = ttl_seconds or get_settings().intelligence_cache_ttl_seconds
        r.setex(key, ttl, json.dumps(payload, default=str))
    except redis.RedisError:
        pass
