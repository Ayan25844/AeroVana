# AeroVana

Synthetic Visual Task & Evaluation Engine for **aerial and drone-view flood-rescue scenes**.

AeroVana generates on-demand multimodal visual reasoning tasks, ground-truth scene graphs, evidence-backed questions, deterministic reference answers, automated validation reports, and three-division VLM benchmarks.

---

## Architecture & Directory Structure

```text
AeroVana/
├── app/                   # Next.js App Router pages
├── components/            # Frontend UI & feature views
├── lib/                   # API client, schemas, types, analytics, demo fixtures
├── public/                # Static assets & demo scene images
├── backend/
│   ├── app/
│   │   ├── api/routes/    # FastAPI endpoints (/api/v1)
│   │   ├── core/          # Settings, SQLite/PostgreSQL database, migrations
│   │   ├── datasets/      # Curated flood background catalog & selection
│   │   ├── providers/     # Image (Agnes, Cloudflare FLUX) & Vision (Gemini, OpenRouter, Groq, Mock)
│   │   ├── renderers/     # Procedural Pillow renderer, compositing, difficulty transforms
│   │   ├── repositories/  # Task & evaluation persistence
│   │   ├── schemas/       # Pydantic v2 models
│   │   ├── services/      # Pipeline, planner, ground truth, questions, validator, evaluation, reports
│   │   └── storage/       # Local PNG & Supabase Storage management
│   ├── migrations/        # PostgreSQL & SQLite SQL migrations
│   ├── scripts/           # Dataset download, classification, Supabase sync, CLI utilities
│   └── tests/             # Pytest suite
├── .env.example           # Unified frontend + backend environment template
├── .gitignore             # Unified git ignore rules
├── compose.yaml           # Docker Compose (dataset-seed, backend, frontend)
├── Dockerfile             # Backend container image
└── Dockerfile.frontend    # Frontend standalone container image
```

### Pipeline Overview

Each task generation request produces **one** complete visual task:
1. **Scene Configuration & NLP Parsing** (`SceneConfig` via Pydantic v2, plus optional natural-language parsing via `GeminiNLPSceneParser`).
2. **Scene Planning & Multi-Mode Rendering** (deterministic Pillow procedural renderer, curated real flood-background compositing with three-division difficulty transforms, or optional Agnes Image 2.5 Flash / Cloudflare FLUX.2 image providers — no text labels inside images).
3. **Independent Ground-Truth Scene Graph** (pixel + normalized `[0, 1]` bounding boxes, visibility, occlusion, spatial relationships, plus human annotation verification).
4. **Evidence-Backed Visual Question Generation** (object counting, spatial reasoning, occlusion/visibility, obstacle identification, cross-object reasoning).
5. **Deterministic Reference-Answer Generation** (computed directly from ground-truth entities, never via an LLM).
6. **Automated 10-Point Task Validation** (+ human visual review and annotation verification status support).
7. **Multimodal Model Evaluation & Three-Division Analytics** (`normal`, `moderate`, `difficult` divisions, deterministic scoring, mock adapters, free-only policy enforcement, multi-provider VLM adapters for Gemini/OpenRouter/Groq, manual external-model submission, task-scoped analytics, and CSV/PDF division reports).

---

## Quick Start (Local Development)

All environment configuration lives in a **single `.env` file at the repository root** (copied from `.env.example`).

### 1. Configure Environment

```powershell
copy .env.example .env
```

`AEROVANA_ENV=development` is the default and works offline with SQLite + local PNGs. Optional AI provider keys (`GEMINI_API_KEY`, `OPENROUTER_API_KEY`, `GROQ_API_KEY`, `AGNES_API_KEY`, `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN`) can be added to `.env`.

### 2. Backend (FastAPI + SQLite)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

> If `python` points to the Windows Store alias, use your installed Python 3.11+ executable directly (e.g. `C:\Users\<USER>\AppData\Local\Programs\Python\Python313\python.exe -m venv .venv`).

- API base URL: `http://localhost:8000/api/v1`
- Interactive OpenAPI docs: `http://localhost:8000/docs`
- SQLite schema is initialized automatically on startup (or manually via `python -m app.core.migrations`).

### 3. Frontend (Next.js)

From the repository root:

```powershell
pnpm install
pnpm dev
```

Open `http://localhost:3000`.

### 4. Docker Compose (Optional)

```powershell
docker compose up --build
```

---

## Environment Modes (`AEROVANA_ENV`)

### 1. Local Development (`AEROVANA_ENV=development`, default)

- **Database**: SQLite at `backend/data/aerovana.sqlite3` (configurable via `AEROVANA_SQLITE_PATH` or `AEROVANA_DATA_DIR`).
- **Image Storage**: Local PNGs under `backend/data/generated/` served at `http://localhost:8000/generated/{task_id}.png`.
- **Isolation**: `DATABASE_URL`, `SUPABASE_URL`, and `SUPABASE_SERVICE_ROLE_KEY` are **ignored** in development mode even if present in `.env`.

### 2. Production (`AEROVANA_ENV=production`)

- **Database**: Supabase / PostgreSQL via `DATABASE_URL` (`DATABASE_SSL_MODE=require` is automatically applied for Supabase hosts).
- **Image Storage**: Supabase Storage bucket (`SUPABASE_STORAGE_BUCKET`, default `aerovana-scenes`).
- **Required Variables**: `AEROVANA_ENV=production`, `DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_STORAGE_BUCKET`. Startup fails immediately if any required variable is missing.
- **Migrations**:
  ```powershell
  cd backend
  python -m app.core.migrations
  python -m app.core.migrations --status
  ```

> [!WARNING]
> **Security:** `SUPABASE_SERVICE_ROLE_KEY` and `DATABASE_URL` grant privileged access to your Supabase project. Keep them strictly on the backend and **never** expose them via `NEXT_PUBLIC_*` variables or commit `.env` to source control.

---

## Curated Flood Datasets & Providers

- **Dataset & utility scripts** (`backend/scripts/`):
  - `download_flood_datasets.py` — downloads and extracts flood imagery datasets into `backend/data/datasets/`
  - `classify_backgrounds.py` — classifies and builds `backend/data/datasets/curated/background_metadata.json`
  - `upload_curated_to_supabase.py` — normalizes paths in `background_metadata.json` and uploads curated assets to `curated/` in Supabase Storage
  - `propose_annotations.py` — CLI utility to run `AgnesAnnotationProposer` on an image
- **Providers**:
  - **Local / Mock**: `ProceduralFloodRenderer`, `BoatCompositingRenderer`, `mock-vision-v1`, `mock-vision-noisy`
  - **External (via `.env` keys)**:
    - `GEMINI_API_KEY` (`gemini-2.5-flash` NLP, `gemini-3.5-flash-lite` vision)
    - `OPENROUTER_API_KEY` (`google/gemma-4-31b-it:free`, `openrouter/free` exploratory router)
    - `GROQ_API_KEY` (`qwen/qwen3.8-27b`, blocked when `AEROVANA_FREE_ONLY_EVALUATION=true`)
    - `AGNES_API_KEY` (`agnes-image-2.5-flash`, `agnes-3.0-flash` annotation proposer)
    - `CLOUDFLARE_ACCOUNT_ID` + `CLOUDFLARE_API_TOKEN` (`@cf/black-forest-labs/flux-2-klein-4b`)

---

## API Endpoints (`/api/v1`)

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/api/v1/health` | Backend health, image renderer status, and vision model provider availability |
| `POST` | `/api/v1/tasks/parse-nlp` | Parse a natural-language flood-rescue description into `NLPSceneSpecification` |
| `POST` | `/api/v1/tasks/generate` | Generate one synthetic flood-rescue scene, ground truth, questions, and validation report |
| `GET` | `/api/v1/tasks` | List generated tasks (`limit`, `offset`, `environment`, `capability`, `validation_status`) |
| `GET` | `/api/v1/tasks/{task_id}` | Retrieve full task details, entities, questions, and validation report |
| `GET` | `/api/v1/tasks/{task_id}/evaluations` | List all evaluation runs scoped to the specified task |
| `POST` | `/api/v1/tasks/{task_id}/validate` | Re-run the 10-point automated validation checks |
| `POST` | `/api/v1/tasks/{task_id}/annotations/propose` | Generate unverified AI bounding-box proposals for a task image |
| `PUT` | `/api/v1/tasks/{task_id}/annotations/draft` | Persist human-edited draft annotations without verifying ground truth |
| `POST` | `/api/v1/tasks/{task_id}/annotations` | Record independently verified entity annotations and generate questions |
| `POST` | `/api/v1/tasks/{task_id}/human-review` | Record human visual review status (`unreviewed`, `approved`, `flagged`) and notes |
| `GET` | `/api/v1/backgrounds` | List eligible curated flood backgrounds from `background_metadata.json` |
| `GET` | `/api/v1/backgrounds/{background_id}/image` | Serve a curated background image for UI preview |
| `POST` | `/api/v1/evaluations/run` | Evaluate a task against one or more model IDs (sends only image + question) |
| `POST` | `/api/v1/evaluations/manual` | Score and persist manually submitted responses from external models |
| `GET` | `/api/v1/evaluations/diagnostics/openrouter-key` | Check `OPENROUTER_API_KEY` validity without exposing credentials |
| `GET` | `/api/v1/evaluations/{evaluation_id}` | Retrieve evaluation responses, scores, and capability breakdown |
| `GET` | `/api/v1/analytics/summary` | Real aggregated metrics from the database |
| `GET` | `/api/v1/analytics/divisions` | Model performance comparison across Normal, Moderate, and Difficult divisions |
| `GET` | `/api/v1/analytics/report.csv` | Download the three-division benchmark report as CSV |
| `GET` | `/api/v1/analytics/report.pdf` | Download the three-division benchmark report as PDF |

---

## Running Tests & Checks

```powershell
# Backend tests (isolated temporary SQLite & directories)
cd backend
python -m pytest -v

# Frontend typecheck & production build
pnpm exec tsc --noEmit
pnpm build
```

---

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
- **Backend (Railway)**: Set `AEROVANA_ENV=production`, `DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_STORAGE_BUCKET`, `AEROVANA_CORS_ORIGINS` (your Vercel URL), plus optional provider keys (`AGNES_API_KEY`, `GEMINI_API_KEY`, `OPENROUTER_API_KEY`, `GROQ_API_KEY`). Sync curated backgrounds with `python backend/scripts/upload_curated_to_supabase.py` and run PostgreSQL migrations with `python -m app.core.migrations`.
