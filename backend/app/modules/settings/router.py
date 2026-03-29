from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException

from app.core.config import get_settings
from app.core.deps import optional_api_key
from app.core.runtime_llm import clear_runtime_keys, patch_runtime_keys, snapshot_masked
from app.modules.settings.schemas import RuntimeLlmKeysBody

router = APIRouter(prefix="/settings", tags=["settings"])
Auth = Annotated[None, Depends(optional_api_key)]


@router.get("/public")
def public_settings() -> dict[str, Any]:
    """Flags for the browser UI (no secrets)."""
    s = get_settings()
    return {
        "allow_runtime_llm_keys": s.allow_runtime_llm_keys,
        "allow_client_llm_headers": s.allow_client_llm_headers,
        "apex_gate_enabled": bool(s.apex_api_key),
    }


@router.get("/runtime-llm-status")
def runtime_llm_status(_: Auth) -> dict[str, Any]:
    return {"overrides": snapshot_masked()}


@router.post("/runtime-llm-keys")
def post_runtime_llm_keys(_: Auth, body: RuntimeLlmKeysBody) -> dict[str, Any]:
    s = get_settings()
    if not s.allow_runtime_llm_keys:
        raise HTTPException(
            403,
            "Runtime LLM keys are disabled. Set APEX_ALLOW_RUNTIME_LLM_KEYS=true on the server (dev only).",
        )
    partial = body.model_dump(exclude_unset=True)
    patch_runtime_keys(partial)
    return {"ok": True, "overrides": snapshot_masked()}


@router.delete("/runtime-llm-keys")
def delete_runtime_llm_keys(_: Auth) -> dict[str, Any]:
    s = get_settings()
    if not s.allow_runtime_llm_keys:
        raise HTTPException(403, "Runtime LLM keys are disabled.")
    clear_runtime_keys()
    return {"ok": True, "overrides": snapshot_masked()}
