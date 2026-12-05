# AeroVana — Synthetic Visual Task & Evaluation Engine (MVP)

AeroVana is an on-demand synthetic visual task generation and multimodal benchmarking platform focused on **aerial and drone-view flood-rescue scenes**.

Each request generates **one** complete visual task:
1. **Scene Configuration** (`SceneConfig` via Pydantic v2)
2. **Deterministic Scene Planning & Procedural Rendering** (Pillow-based aerial flood renderer, no text labels inside images)
3. **Independent Ground-Truth Scene Graph** (pixel + normalized `[0, 1]` bounding boxes, visibility, occlusion, spatial relationships)
4. **Evidence-Backed Visual Question Generation** (object counting, spatial reasoning, occlusion/visibility, obstacle identification, cross-object reasoning)
5. **Deterministic Reference-Answer Generation** (computed directly from ground-truth entities, never via an LLM)
6. **Automated 10-Point Task Validation** (+ human visual review status support)
7. **Multimodal Model Evaluation & Analytics** (SQLite in development, PostgreSQL in production, deterministic scoring, mock adapters + optional Gemini vision adapter)

---

## Setup & Installation (Windows / PowerShell)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

> If `python` points to the Windows Store alias, use your installed Python 3.11+ executable directly (e.g. `C:\Users\<USER>\AppData\Local\Programs\Python\Python313\python.exe -m venv .venv`).

---

## Environment Modes (`AEROVANA_ENV`)

AeroVana selects its database and image storage backend explicitly via `AEROVANA_ENV`:

### 1. Local Development (`AEROVANA_ENV=development`, default)

- **Database**: SQLite at `backend/data/aerovana.sqlite3` (configurable via `AEROVANA_SQLITE_PATH` or `AEROVANA_DATA_DIR`).
- **Image Storage**: Local PNGs under `backend/data/generated/` served at `http://localhost:8000/generated/{task_id}.png`.
- **Isolation**: `DATABASE_URL`, `SUPABASE_URL`, and `SUPABASE_SERVICE_ROLE_KEY` are **ignored** in development mode even if present in the environment.
- **Migrations**: Applied automatically on FastAPI startup, or manually via:
  ```powershell
  cd backend
  .\.venv\Scripts\python.exe -m app.core.migrations
  ```

### 2. Production (`AEROVANA_ENV=production`)

- **Database**: Supabase / PostgreSQL via `DATABASE_URL` (with `DATABASE_SSL_MODE=require` automatically applied for Supabase hosts).
- **Image Storage**: Supabase Storage bucket (`SUPABASE_STORAGE_BUCKET`, default `aerovana-scenes`).
- **Required Environment Variables**:
  - `AEROVANA_ENV=production`
  - `DATABASE_URL`
  - `SUPABASE_URL`
  - `SUPABASE_SERVICE_ROLE_KEY`
  - `SUPABASE_STORAGE_BUCKET`
  - Missing any required variable fails startup immediately; production never falls back to SQLite or local image storage.
- **Migrations**:
  ```powershell
  cd backend
  .\.venv\Scripts\python.exe -m app.core.migrations
  ```
  To inspect migration status without applying changes:
  ```powershell
  .\.venv\Scripts\python.exe -m app.core.migrations --status
  ```

> [!WARNING]
> **Security:** `SUPABASE_SERVICE_ROLE_KEY` and `DATABASE_URL` grant privileged access to your Supabase project. Keep them strictly on the backend and **never** expose them to the Next.js frontend (`NEXT_PUBLIC_*`) or commit them to source control.

---

## Running the FastAPI Backend

```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

- API base URL: `http://localhost:8000/api/v1`
- Interactive OpenAPI docs: `http://localhost:8000/docs`
- Generated images (development): saved in `backend/data/generated/` and served at `/generated/{task_id}.png`
- Generated images (production): uploaded to Supabase Storage (`aerovana-scenes` bucket) and served via public Supabase URLs
- CORS enabled by default for `http://localhost:3000` (Next.js frontend).

---

## Running Tests

Tests run in isolated temporary directories with an isolated temporary SQLite database and cleared production credentials:

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```

---

## API Endpoints (`/api/v1`)

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/api/v1/health` | Backend health, image renderer status, and vision model provider availability |
| `POST` | `/api/v1/tasks/generate` | Generate one synthetic flood-rescue scene, ground truth, questions, reference answers, and validation report |
| `GET` | `/api/v1/tasks` | List generated tasks (supports `limit`, `offset`, `environment`, `capability`, `validation_status`) |
| `GET` | `/api/v1/tasks/{task_id}` | Retrieve full task details, entities, questions, and validation report |
| `POST` | `/api/v1/tasks/{task_id}/validate` | Re-run the 10-point automated validation checks |
| `POST` | `/api/v1/tasks/{task_id}/human-review` | Record human visual review status (`unreviewed`, `approved`, `flagged`) and notes |
| `POST` | `/api/v1/evaluations/run` | Evaluate a task against one or more model IDs (sends only image + question to the model) |
| `GET` | `/api/v1/evaluations/{evaluation_id}` | Retrieve evaluation responses, scores, and capability breakdown |
| `GET` | `/api/v1/analytics/summary` | Real aggregated metrics from the database (tasks, validation, accuracy by model/capability/error) |
