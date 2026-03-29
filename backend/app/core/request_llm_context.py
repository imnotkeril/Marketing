"""Per-request LLM keys from trusted client headers (local dev / single-user)."""

from __future__ import annotations

from contextvars import ContextVar, Token
from typing import Mapping

_keys: ContextVar[dict[str, str] | None] = ContextVar("client_llm_headers", default=None)

HEADER_MAP = (
    ("openai", "x-client-openai-key"),
    ("anthropic", "x-client-anthropic-key"),
    ("perplexity", "x-client-perplexity-key"),
    ("xai", "x-client-xai-key"),
)


def extract_from_headers(headers: Mapping[str, str]) -> dict[str, str] | None:
    out: dict[str, str] = {}
    for slot, name in HEADER_MAP:
        v = headers.get(name)
        if v and str(v).strip():
            out[slot] = str(v).strip()
    return out or None


def bind_keys(keys: dict[str, str] | None) -> Token:
    return _keys.set(keys)


def reset_keys(token: Token) -> None:
    _keys.reset(token)


def get_request_key(slot: str) -> str | None:
    d = _keys.get()
    if not d:
        return None
    return d.get(slot)
