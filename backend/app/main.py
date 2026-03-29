import logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db.session import get_db
from app.core.ai_router.router import get_daily_spend_total
from app.modules.autopilot.router import router as autopilot_router
from app.modules.content.router import router as content_router
from app.modules.intelligence.router import router as intelligence_router
from app.modules.outreach.router import router as outreach_router
from app.modules.pipeline.router import router as pipeline_router
from app.modules.prospecting.router import router as prospecting_router
from app.modules.settings.router import router as settings_router

logging.basicConfig(level=logging.INFO)
log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    from app.core.event_bus import subscribe

    async def _on_trigger(payload: dict) -> None:
        log.info("event trigger.high_priority %s", payload.get("company_id"))

    subscribe("trigger.high_priority", _on_trigger)
    yield


app = FastAPI(title=get_settings().app_name, version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def client_llm_header_middleware(request: Request, call_next):
    """Optional LLM keys from browser (X-Client-*-Key); see allow_client_llm_headers."""
    from app.core.request_llm_context import bind_keys, extract_from_headers, reset_keys

    settings = get_settings()
    if not settings.allow_client_llm_headers:
        return await call_next(request)
    keys = extract_from_headers(request.headers)
    token = bind_keys(keys)
    try:
        return await call_next(request)
    finally:
        reset_keys(token)

app.include_router(intelligence_router, prefix="/api")
app.include_router(prospecting_router, prefix="/api")
app.include_router(outreach_router, prefix="/api")
app.include_router(pipeline_router, prefix="/api")
app.include_router(content_router, prefix="/api")
app.include_router(autopilot_router, prefix="/api")
app.include_router(settings_router, prefix="/api")


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "ts": datetime.now(timezone.utc).isoformat()}


@app.get("/api/health/db")
def health_db(db: Session = Depends(get_db)) -> dict:
    """Verify Postgres is reachable and migrations have been applied."""
    try:
        db.execute(text("SELECT 1"))
        return {"status": "ok", "database": "connected"}
    except Exception as e:
        return {"status": "error", "database": "disconnected", "detail": str(e)}


@app.get("/api/health/ai-spend")
def ai_spend(db: Session = Depends(get_db)) -> dict:
    total = get_daily_spend_total(db)
    alert = get_settings().ai_daily_cost_alert_usd
    return {
        "today_usd": float(total),
        "alert_threshold_usd": alert,
        "alert": float(total) > alert,
    }

