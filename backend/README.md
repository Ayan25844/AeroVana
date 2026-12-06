# AeroVana — Synthetic Visual Task & Evaluation Engine

AeroVana is an on-demand synthetic visual task generation and multimodal benchmarking platform focused on **aerial and drone-view flood-rescue scenes**.

Each request generates **one** complete visual task:
1. **Scene Configuration & NLP Parsing** (`SceneConfig` via Pydantic v2, plus optional natural-language parsing via `GeminiNLPSceneParser`)
2. **Scene Planning & Multi-Mode Rendering** (deterministic Pillow procedural renderer, curated real flood-background compositing with three-division difficulty transforms, or optional Agnes Image 2.5 Flash / Cloudflare FLUX.2 image providers — no text labels inside images)
3. **Independent Ground-Truth Scene Graph** (pixel + normalized `[0, 1]` bounding boxes, visibility, occlusion, spatial relationships, plus human annotation verification)
4. **Evidence-Backed Visual Question Generation** (object counting, spatial reasoning, occlusion/visibility, obstacle identification, cross-object reasoning)
5. **Deterministic Reference-Answer Generation** (computed directly from ground-truth entities, never via an LLM)
6. **Automated 10-Point Task Validation** (+ human visual review and annotation verification status support)
7. **Multimodal Model Evaluation & Three-Division Analytics** (SQLite in development, PostgreSQL in production, deterministic scoring, mock adapters, free-only policy enforcement, multi-provider VLM adapters for Gemini/OpenRouter/Groq, manual external-model submission, task-scoped analytics, and CSV/PDF division reports)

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

## Curated Flood Datasets & Image Providers

AeroVana supports real aerial flood-background datasets (`AEROVANA_DATASETS_DIR`, default `data/datasets`) and optional generative image providers:

- **Dataset preparation scripts** (in `backend/scripts/`):
  - `download_flood_datasets.py` — downloads and extracts flood imagery datasets into `data/datasets/`
  - `classify_backgrounds.py` — classifies and builds `data/datasets/curated/background_metadata.json`
  - `upload_curated_to_supabase.py` — normalizes paths in `background_metadata.json` to relative POSIX paths and uploads curated images/masks to `curated/` in Supabase Storage
  - `propose_annotations.py` — CLI utility to run `AgnesAnnotationProposer` on an image and write JSON, annotated preview PNG, and Markdown report outputs
- **Optional external providers** (configured in `backend/.env`):
  - `GEMINI_API_KEY`, `AEROVANA_GEMINI_NLP_MODEL` (default `gemini-2.5-flash`), and `AEROVANA_GEMINI_VISION_MODEL` (default `gemini-3.5-flash-lite`) — enables `GeminiNLPSceneParser` (`/api/v1/tasks/parse-nlp`) and `GeminiVisionProvider` (including direct Gemma 4 models)
  - `OPENROUTER_API_KEY` & `OPENROUTER_VISION_MODEL` (default `google/gemma-4-31b-it:free`) — enables `OpenRouterVisionProvider` free-tier models and exploratory `openrouter/free` router
  - `GROQ_API_KEY` & `GROQ_VISION_MODEL` (default `qwen/qwen3.8-27b`) — enables `GroqVisionProvider` (blocked when `AEROVANA_FREE_ONLY_EVALUATION=true`)
  - `AEROVANA_FREE_ONLY_EVALUATION` (default `true`) — blocks paid, trial, and unknown-pricing vision models during evaluation
  - `AGNES_API_KEY`, `AGNES_IMAGE_MODEL` (default `agnes-image-2.5-flash`), `AGNES_TIMEOUT_SECONDS` — enables `AgnesImageProvider` image-to-image scene editing and `AgnesAnnotationProposer` (`agnes-3.0-flash`)
  - `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_FLUX_MODEL` (default `@cf/black-forest-labs/flux-2-klein-4b`), `CLOUDFLARE_TIMEOUT_SECONDS` — enables `CloudflareFluxProvider` asset/scene generation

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
- Curated backgrounds (production): metadata is read from `data/datasets/curated/background_metadata.json` and selected images are downloaded/cached on demand from `curated/` in Supabase Storage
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
| `POST` | `/api/v1/tasks/parse-nlp` | Parse a natural-language flood-rescue description into a structured `NLPSceneSpecification` |
| `POST` | `/api/v1/tasks/generate` | Generate one synthetic flood-rescue scene, ground truth, questions, reference answers, and validation report |
| `GET` | `/api/v1/tasks` | List generated tasks (supports `limit`, `offset`, `environment`, `capability`, `validation_status`) |
| `GET` | `/api/v1/tasks/{task_id}` | Retrieve full task details, entities, questions, and validation report |
| `GET` | `/api/v1/tasks/{task_id}/evaluations` | List all evaluation runs scoped strictly to the specified task |
| `POST` | `/api/v1/tasks/{task_id}/validate` | Re-run the 10-point automated validation checks |
| `POST` | `/api/v1/tasks/{task_id}/annotations/propose` | Generate unverified AI bounding-box proposals for a task image |
| `PUT` | `/api/v1/tasks/{task_id}/annotations/draft` | Persist human-edited draft annotations without verifying ground truth |
| `POST` | `/api/v1/tasks/{task_id}/annotations` | Record independently verified entity annotations and generate questions |
| `POST` | `/api/v1/tasks/{task_id}/human-review` | Record human visual review status (`unreviewed`, `approved`, `flagged`) and notes |
| `GET` | `/api/v1/backgrounds` | List eligible curated flood backgrounds from `background_metadata.json` |
| `GET` | `/api/v1/backgrounds/{background_id}/image` | Serve a curated background image for UI preview |
| `POST` | `/api/v1/evaluations/run` | Evaluate a task against one or more model IDs (sends only image + question to the model) |
| `POST` | `/api/v1/evaluations/manual` | Score and persist manually submitted responses from external models |
| `GET` | `/api/v1/evaluations/diagnostics/openrouter-key` | Check `OPENROUTER_API_KEY` validity via `/api/v1/key` without exposing credentials |
| `GET` | `/api/v1/evaluations/{evaluation_id}` | Retrieve evaluation responses, scores, and capability breakdown |
| `GET` | `/api/v1/analytics/summary` | Real aggregated metrics from the database (tasks, validation, accuracy by model/capability/error) |
| `GET` | `/api/v1/analytics/divisions` | Model performance comparison across Normal, Moderate, and Difficult benchmark divisions |
| `GET` | `/api/v1/analytics/report.csv` | Download the three-division benchmark report as CSV |
| `GET` | `/api/v1/analytics/report.pdf` | Download the three-division benchmark report as PDF |

---

## Implementation Status & Providers

- **Implemented locally (no external API required):**
  - Deterministic `ScenePlanner`, `ProceduralFloodRenderer` (Pillow), `CompositingRenderer`, and three-division `difficulty_transforms`
  - Curated flood background catalog (`app/datasets/`)
  - `GroundTruthEngine`, `QuestionGenerator`, `ReferenceAnswerEngine`, `TaskValidator`
  - Environment-specific persistence: SQLite + local PNGs in `development`; PostgreSQL (`DATABASE_URL`, migrations in `migrations/`) and Supabase Storage (`aerovana-scenes` bucket) in `production`
  - Deterministic scoring engine, manual evaluation scoring, and real-data analytics + CSV/PDF reporting (`app/services/reporting.py`)
- **Mocked for repeatable testing:**
  - `mock-vision-v1` and `mock-vision-noisy` (`MockVisionProvider`) — deterministic local test adapters that inspect image bytes/questions without reading ground-truth metadata. They do not represent real VLM capabilities.
- **Requires external credentials:**
  - `GeminiVisionProvider` & `GeminiNLPSceneParser` — require `GEMINI_API_KEY` (defaults: `AEROVANA_GEMINI_VISION_MODEL=gemini-3.5-flash-lite` for vision, `AEROVANA_GEMINI_NLP_MODEL=gemini-2.5-flash` for NLP). When unconfigured, the backend reports `api_key_missing` / `provider_unavailable` instead of fabricating responses.
  - `OpenRouterVisionProvider` — requires `OPENROUTER_API_KEY` (default `OPENROUTER_VISION_MODEL=google/gemma-4-31b-it:free`, plus catalogue free models and exploratory `openrouter/free` router).
  - `GroqVisionProvider` — requires `GROQ_API_KEY` (default `GROQ_VISION_MODEL=qwen/qwen3.8-27b`, blocked when `AEROVANA_FREE_ONLY_EVALUATION=true`).
  - `AgnesImageProvider` & `AgnesAnnotationProposer` — require `AGNES_API_KEY` (defaults `agnes-image-2.5-flash` and `agnes-3.0-flash`).
  - `CloudflareFluxProvider` — requires `CLOUDFLARE_ACCOUNT_ID` and `CLOUDFLARE_API_TOKEN` (default `@cf/black-forest-labs/flux-2-klein-4b`).
