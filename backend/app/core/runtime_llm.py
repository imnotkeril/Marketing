"""In-memory LLM key overrides (optional; gated by settings)."""

from __future__ import annotations

from threading import Lock

from app.core.request_llm_context import get_request_key

_lock = Lock()
_openai: str | None = None
_anthropic: str | None = None
_perplexity: str | None = None
_xai: str | None = None


def set_runtime_keys(
    *,
    openai_api_key: str | None = None,
    anthropic_api_key: str | None = None,
    perplexity_api_key: str | None = None,
    xai_api_key: str | None = None,
) -> None:
    """Replace all overrides (used for full reset flows). Empty string clears that slot."""
    global _openai, _anthropic, _perplexity, _xai
    with _lock:

        def _apply(cur: str | None, new: str | None) -> str | None:
            if new is None:
                return cur
            s = new.strip()
            return None if s == "" else s

        _openai = _apply(_openai, openai_api_key)
        _anthropic = _apply(_anthropic, anthropic_api_key)
        _perplexity = _apply(_perplexity, perplexity_api_key)
        _xai = _apply(_xai, xai_api_key)


def patch_runtime_keys(updates: dict[str, str | None]) -> None:
    """Only keys present in ``updates`` are changed; empty string clears override."""
    global _openai, _anthropic, _perplexity, _xai
    with _lock:
        if "openai_api_key" in updates:
            v = updates["openai_api_key"]
            _openai = None if v is None or v.strip() == "" else v.strip()
        if "anthropic_api_key" in updates:
            v = updates["anthropic_api_key"]
            _anthropic = None if v is None or v.strip() == "" else v.strip()
        if "perplexity_api_key" in updates:
            v = updates["perplexity_api_key"]
            _perplexity = None if v is None or v.strip() == "" else v.strip()
        if "xai_api_key" in updates:
            v = updates["xai_api_key"]
            _xai = None if v is None or v.strip() == "" else v.strip()


def clear_runtime_keys() -> None:
    global _openai, _anthropic, _perplexity, _xai
    with _lock:
        _openai = _anthropic = _perplexity = _xai = None


def effective_openai_key(env_value: str) -> str:
    r = get_request_key("openai")
    if r:
        return r
    with _lock:
        if _openai:
            return _openai
    return env_value


def effective_anthropic_key(env_value: str) -> str:
    r = get_request_key("anthropic")
    if r:
        return r
    with _lock:
        if _anthropic:
            return _anthropic
    return env_value


def effective_perplexity_key(env_value: str) -> str:
    r = get_request_key("perplexity")
    if r:
        return r
    with _lock:
        if _perplexity:
            return _perplexity
    return env_value


def effective_xai_key(env_value: str) -> str:
    r = get_request_key("xai")
    if r:
        return r
    with _lock:
        if _xai:
            return _xai
    return env_value


def snapshot_masked() -> dict[str, bool]:
    """Which overrides are set (never return secret values)."""
    with _lock:
        return {
            "openai": bool(_openai),
            "anthropic": bool(_anthropic),
            "perplexity": bool(_perplexity),
            "xai": bool(_xai),
        }
