# SentinelX AI — FastAPI Backend (`apps/api`)

## Quick Start (Local Development)

```bash
cd apps/api
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
```

## Database Migrations (Neon PostgreSQL / Local)

```bash
# Set DATABASE_URL in root .env (see .env.example)
alembic upgrade head
```

Seed demo users (`admin@sentinelx.local`, `analyst@sentinelx.local`, `viewer@sentinelx.local` — password `SentinelX123!`) using `database/seed.sql`.

## Run API Server & Swagger Docs

```bash
uvicorn app.main:app --reload --port 8000
```

- Swagger UI: `http://localhost:8000/docs`
- OpenAPI JSON: `http://localhost:8000/api/v1/openapi.json`
- Health Check: `GET http://localhost:8000/api/v1/health`

## Run Tests

```bash
pytest -v
```
