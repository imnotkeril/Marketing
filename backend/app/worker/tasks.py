"""Background tasks — intelligence refresh, RSS."""

import asyncio
import logging

from app.worker.celery_app import celery_app

log = logging.getLogger(__name__)


@celery_app.task(name="apex.intelligence.refresh_all")
def refresh_intelligence_scheduled() -> str:
    """TZ §3.1 RefreshScheduler: daily refresh for saved companies (with domain)."""
    from app.core.config import get_settings
    from app.core.db.models.company import Company
    from app.core.db.session import SessionLocal
    from app.modules.intelligence import service as intel_service

    max_n = get_settings().intelligence_daily_refresh_max_companies

    db = SessionLocal()
    try:
        q = (
            db.query(Company)
            .filter(Company.domain.isnot(None))
            .order_by(Company.last_enriched_at.asc().nulls_first(), Company.created_at.asc())
        )
        companies = q.limit(max_n).all()
    finally:
        db.close()

    ok = 0
    errors = 0

    async def _run_one(name: str, domain: str) -> None:
        nonlocal ok, errors
        session = SessionLocal()
        try:
            await intel_service.run_analyze(session, name, domain, skip_cache=True)
            ok += 1
        except Exception:
            errors += 1
            log.exception("intelligence refresh failed for %s (%s)", name, domain)
        finally:
            session.close()

    async def _run_all() -> None:
        for comp in companies:
            if not comp.domain:
                continue
            await _run_one(comp.name, comp.domain.strip())

    asyncio.run(_run_all())
    return f"refresh_all companies={len(companies)} ok={ok} errors={errors}"


@celery_app.task(name="apex.content.ingest_rss")
def ingest_rss_task(source_id: str) -> str:
    import uuid

    from app.core.db.session import SessionLocal
    from app.modules.content import service as content_service

    db = SessionLocal()
    try:
        result = content_service.ingest_rss(db, uuid.UUID(source_id))
        return f"ingested {result['ingested']} (entries_in_feed={result['entries_in_feed']})"
    finally:
        db.close()
