# Getting started

## Prerequisites

Either:

- **Docker** and **Docker Compose**, or  
- **Local:** Python 3.11+, Node.js 20+, PostgreSQL 16, Redis 7

## Run with Docker Compose

From the repository root:

```bash
docker compose up --build
```

| Service | Role |
|---------|------|
| `db` | PostgreSQL |
| `redis` | Cache and Celery broker |
| `backend` | API (`uvicorn`); runs `alembic upgrade head` on start |
| `worker` | Celery worker |
| `beat` | Celery beat (scheduled jobs) |
| `frontend` | Next.js |

URLs:

- UI: `http://localhost:3000`
- API: `http://localhost:8000`
- OpenAPI: `http://localhost:8000/docs`

Put secrets in a `.env` file next to `docker-compose.yml` (Compose substitutes `${VAR}` from the host environment or that file). Example:

```env
ANTHROPIC_API_KEY=sk-ant-...
OPENAI_API_KEY=sk-...
PERPLEXITY_API_KEY=pplx-...
XAI_API_KEY=xai-...
APEX_API_KEY=your-long-random-secret
```

If LLM keys are empty, endpoints that call models will fail; Postgres and the UI still start.

Defaults in `docker-compose.yml` match `backend/app/core/config.py` (database user `apex`, password `apex`, database `apex`). Change them for production.

## Run without Docker

1. Start PostgreSQL and Redis. Default connection strings match `Settings` in `backend/app/core/config.py` (`postgresql+psycopg://apex:apex@localhost:5432/apex`, `redis://localhost:6379/0`). Override with `DATABASE_URL`, `REDIS_URL`, `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND` if needed.

2. Backend (from `backend/`):

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# Unix: source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

3. Celery (two terminals, same venv and env vars as the API):

```bash
celery -A app.worker.celery_app worker --loglevel=info
celery -A app.worker.celery_app beat --loglevel=info
```

4. Frontend (from `frontend/`):

```bash
npm install
npm run dev
```

Set `NEXT_PUBLIC_API_URL` in `frontend/.env.local` if the API is not at `http://localhost:8000`. The in-app connection panel can override the base URL via `localStorage` (see `frontend/lib/api-base.ts`).

## Environment variables

| Variable | Purpose |
|----------|---------|
| `DATABASE_URL` | SQLAlchemy URL for PostgreSQL |
| `REDIS_URL` | Redis for cache |
| `CELERY_BROKER_URL` / `CELERY_RESULT_BACKEND` | Celery |
| `ANTHROPIC_API_KEY` | Claude (primary for structured text and many routes) |
| `OPENAI_API_KEY` | Fallback in the AI router |
| `PERPLEXITY_API_KEY` | Research / company search |
| `XAI_API_KEY` | Grok / social-style monitoring in the intelligence flow |
| `APEX_API_KEY` | If set, requests must send matching `X-API-Key` or they get `401`. Empty = no check |
| `PINECONE_API_KEY`, `PINECONE_INDEX_NAME`, … | Optional long-term memory for Auto-Pilot |
| `ALLOW_CLIENT_LLM_HEADERS` | When `true`, browser can send provider keys via headers (dev only; turn off on public hosts) |
| `CORS_ORIGINS` | Comma-separated origins for the API |

Full list and defaults: `backend/app/core/config.py`.

## Where to get API keys

| Key | Provider console |
|-----|------------------|
| Anthropic | https://console.anthropic.com/ |
| OpenAI | https://platform.openai.com/ |
| Perplexity | https://www.perplexity.ai/ (API section) |
| xAI (Grok) | https://console.x.ai/ |
| Pinecone | https://www.pinecone.io/ |

You can also store LLM keys in the app settings UI when `ALLOW_CLIENT_LLM_HEADERS` is enabled instead of putting them only in server env.

## Verify the install

- `GET http://localhost:8000/api/health` — API up  
- `GET http://localhost:8000/api/health/db` — database reachable  
- Open `http://localhost:8000/docs` and run a simple GET
