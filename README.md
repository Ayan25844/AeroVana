# AeroVana

Synthetic Visual Task & Evaluation Engine for aerial and drone-view flood-rescue scenes.

## Architecture

- **Frontend**: Next.js (App Router) in `app/`, `components/`, `lib/`
- **Backend**: FastAPI + Pydantic v2 in `backend/`
- **Environment Modes (`AEROVANA_ENV`)**:
  - **`development` (default)**: Local SQLite (`backend/data/aerovana.sqlite3`) + local PNGs (`backend/data/generated/` served at `/generated/{task_id}.png`). Works completely offline without Supabase or PostgreSQL credentials.
  - **`production`**: Supabase PostgreSQL (`DATABASE_URL`) + Supabase Storage (`SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_STORAGE_BUCKET`). Fails fast if required production variables are missing.

## Quick Start (Local Development)

### 1. Backend (SQLite + FastAPI)

See [backend/README.md](backend/README.md) for full setup details.

1. Copy `backend/.env.example` to `backend/.env` (`AEROVANA_ENV=development` is the default):
   ```powershell
   cd backend
   copy .env.example .env
   ```
2. Install dependencies and start the API server (SQLite schema is initialized automatically on startup):
   ```powershell
   pip install -r requirements.txt
   python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
   ```
3. Run tests (uses isolated temporary SQLite databases and temp directories):
   ```powershell
   python -m pytest -v
   ```

### 2. Frontend (Next.js)

1. Copy `.env.example` to `.env.local` (defaults `NEXT_PUBLIC_API_BASE_URL=http://localhost:8000/api/v1`).
2. Start the frontend:
   ```powershell
   pnpm install
   pnpm dev
   ```

## Production Deployment

- **Frontend (Vercel)**: Set `NEXT_PUBLIC_API_BASE_URL` to your Railway backend URL (e.g. `https://<your-railway-service>.up.railway.app/api/v1`). Never expose `DATABASE_URL` or `SUPABASE_SERVICE_ROLE_KEY` to `NEXT_PUBLIC_*` variables.
- **Backend (Railway)**: Set `AEROVANA_ENV=production`, `DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_STORAGE_BUCKET`, and `AEROVANA_CORS_ORIGINS` (your Vercel URL). Run PostgreSQL migrations with `python -m app.core.migrations`.
