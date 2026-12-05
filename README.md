# AeroVana

Synthetic Visual Task & Evaluation Engine for aerial and drone-view flood-rescue scenes.

## Architecture

- **Frontend**: Next.js (App Router) in `app/`, `components/`, `lib/`
- **Backend**: FastAPI + Pydantic v2 in `backend/`
- **Database**: **PostgreSQL** (sole DBMS across local development, testing, and Supabase production)

## Quick Start

### 1. Backend (PostgreSQL + FastAPI)

See [backend/README.md](backend/README.md) for full setup details.

1. Create a PostgreSQL database (local PostgreSQL or Supabase) and configure `backend/.env` from `backend/.env.example`:
   ```env
   DATABASE_URL=postgresql://postgres:<password>@localhost:5432/aerovana
   ```
   For Supabase, use your project's connection string with `?sslmode=require` (or set `DATABASE_SSL_MODE=require`).
2. Install dependencies and run migrations:
   ```powershell
   cd backend
   pip install -r requirements.txt
   python -m app.core.migrations
   ```
3. Start the API server:
   ```powershell
   python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
   ```
4. Run tests (requires `TEST_DATABASE_URL` or `DATABASE_URL` pointing to a reachable PostgreSQL instance):
   ```powershell
   python -m pytest -v
   ```

### 2. Frontend (Next.js)

```powershell
pnpm install
pnpm dev
```
