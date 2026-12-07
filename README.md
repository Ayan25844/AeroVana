# AeroVana

Synthetic Visual Task & Evaluation Engine for aerial and drone-view flood-rescue scenes.

## Architecture

- **Frontend**: Next.js (App Router) in `app/`, `components/`, `lib/`
- **Backend**: FastAPI + Pydantic v2 in `backend/`
- **Environment Modes (`AEROVANA_ENV`)**:
  - **`development` (default)**: Local SQLite (`backend/data/aerovana.sqlite3`) + local PNGs (`backend/data/generated/` served at `/generated/{task_id}.png`). Works completely offline without Supabase or PostgreSQL credentials.
  - **`production`**: Supabase PostgreSQL (`DATABASE_URL`) + Supabase Storage (`SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_STORAGE_BUCKET`). Fails fast if required production variables are missing.
- **Scene & Benchmark Pipeline**:
  - Procedural Pillow renderer, curated flood-background compositing (`backend/app/datasets/`), and optional Agnes Image 2.5 Flash / Cloudflare FLUX.2 image providers
  - Three-division benchmarking (`normal`, `moderate`, `difficult`) with deterministic difficulty transforms
  - Optional Gemini NLP scene parsing (`/api/v1/tasks/parse-nlp`), AI annotation proposals + human draft/verification workflow, task-scoped analytics (`/tasks/[id]/analytics`), manual external-model evaluation, and CSV/PDF division reports

## Quick Start (Local Development)

### 1. Backend (SQLite + FastAPI)

See [backend/README.md](backend/README.md) for full setup details.

1. Copy `backend/.env.example` to `backend/.env` (`AEROVANA_ENV=development` is the default; optional AI provider keys like `GEMINI_API_KEY`, `OPENROUTER_API_KEY`, `GROQ_API_KEY`, `AGNES_API_KEY`, `CLOUDFLARE_ACCOUNT_ID` / `CLOUDFLARE_API_TOKEN` can also be configured):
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

## Docker Compose (Local)

Build and start the frontend and backend together:

```sh
docker compose up --build -d
```

Open `http://localhost:3000`. The FastAPI backend is available at `http://localhost:8000`, and SQLite data persists in the `aerovana_compose_data` volume. Optional provider credentials can be set in `backend/.env.docker` using `backend/.env.docker.example` as a template.

Check service health and follow logs:

```sh
docker compose ps
docker compose logs -f backend frontend
```

Restart running containers without rebuilding or removing persisted data:

```sh
docker compose restart backend frontend
```

After changing application code or dependencies, rebuild and wait for both services to become healthy:

```sh
docker compose up --build -d --wait
```

Stop and remove the containers while keeping the database and generated data:

```sh
docker compose down
```

The named volume is deliberately preserved by `down`. To permanently erase all local application data and start fresh, run `docker compose down --volumes` and then `docker compose up --build -d --wait`. **This deletes the SQLite database, generated images, and seeded dataset files.**

The host ports default to `3000` and `8000`. Override them with `FRONTEND_PORT` and `BACKEND_PORT`. Since `NEXT_PUBLIC_API_BASE_URL` is embedded during the frontend build, set it before building if the browser should use a different backend URL, for example:

```sh
BACKEND_PORT=18000 FRONTEND_PORT=13000 \
NEXT_PUBLIC_API_BASE_URL=http://localhost:18000/api/v1 \
AEROVANA_PUBLIC_BASE_URL=http://localhost:18000 \
AEROVANA_CORS_ORIGINS=http://localhost:13000 \
docker compose up --build -d
```

## Production Deployment

- **Frontend (Vercel)**: Set `NEXT_PUBLIC_API_BASE_URL` to your Railway backend URL (e.g. `https://<your-railway-service>.up.railway.app/api/v1`). Never expose `DATABASE_URL` or `SUPABASE_SERVICE_ROLE_KEY` to `NEXT_PUBLIC_*` variables.
- **Backend (Railway)**: Set `AEROVANA_ENV=production`, `DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_STORAGE_BUCKET`, `AEROVANA_CORS_ORIGINS` (your Vercel URL), plus `AGNES_API_KEY` (curated scene editing & AI annotation proposals), `GEMINI_API_KEY` (NLP scene parsing & Gemini vision evaluation), and optionally `OPENROUTER_API_KEY` / `GROQ_API_KEY` (`AEROVANA_FREE_ONLY_EVALUATION=true` by default). Sync curated backgrounds to Supabase Storage with `python backend/scripts/upload_curated_to_supabase.py` and run PostgreSQL migrations with `python -m app.core.migrations`.
