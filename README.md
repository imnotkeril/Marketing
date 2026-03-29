# APEX Marketing

B2B marketing stack: company intelligence, ICP prospecting, outreach sequences, content pipeline, CRM-style deals, and an Auto-Pilot orchestration layer. **Backend:** FastAPI, PostgreSQL, Redis, Celery. **Frontend:** Next.js.

## Capabilities

| Area | What it does |
|------|----------------|
| **Intelligence** | Company research, triggers, contact score, Redis cache, batch refresh, trending feed |
| **Prospecting** | ICP profiles, company search, lead lists, fit/priority scoring, filters |
| **Outreach** | Message generation (email / LinkedIn), sequences, statuses, stats, A/B labels |
| **Content** | Sources, raw posts, drafts, calendar, style presets (some channels depend on env) |
| **Pipeline** | Deals, stages, tasks, meeting notes with LLM extraction, forecast and stats |
| **Auto-Pilot** | Goals/budget config, daily planning graph, decision log, KPI aggregation, safety checks |

Interactive API: `http://localhost:8000/docs` after the API is up.

## Repository layout

- `backend/` — FastAPI app, Alembic migrations, Celery worker/beat
- `frontend/` — Next.js UI
- `docker-compose.yml` — full stack for local or server use

Internal specs live under `documents/` (ignored by git per `.gitignore`).

## Documentation

- **[Run and configure](docs/GETTING_STARTED.md)** — Docker and local setup, environment variables, API keys, health checks
