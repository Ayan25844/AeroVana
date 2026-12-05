# AeroVana — Synthetic Visual Task & Evaluation Engine (MVP)

AeroVana is an on-demand synthetic visual task generation and multimodal benchmarking platform focused on **aerial and drone-view flood-rescue scenes**.

Each request generates **one** complete visual task:
1. **Scene Configuration** (`SceneConfig` via Pydantic v2)
2. **Deterministic Scene Planning & Procedural Rendering** (Pillow-based aerial flood renderer, no text labels inside images)
3. **Independent Ground-Truth Scene Graph** (pixel + normalized `[0, 1]` bounding boxes, visibility, occlusion, spatial relationships)
4. **Evidence-Backed Visual Question Generation** (object counting, spatial reasoning, occlusion/visibility, obstacle identification, cross-object reasoning)
5. **Deterministic Reference-Answer Generation** (computed directly from ground-truth entities, never via an LLM)
6. **Automated 10-Point Task Validation** (+ human visual review status support)
7. **Multimodal Model Evaluation & Analytics** (PostgreSQL persistence, deterministic scoring, mock adapters + optional Gemini vision adapter)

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

## Database Setup (PostgreSQL / Supabase)

PostgreSQL is the **sole database engine** used by AeroVana across local development, testing, and production (Supabase).

### Environment Variables

Configure these in `backend/.env` (never commit real credentials):

- `DATABASE_URL`: PostgreSQL connection string.
  - Local example: `postgresql://postgres:<password>@localhost:5432/aerovana`
  - Supabase example: `postgresql://postgres.<project-ref>:<password>@aws-0-<region>.pooler.supabase.com:6543/postgres?sslmode=require`
- `TEST_DATABASE_URL` *(optional)*: Dedicated PostgreSQL database for pytest (falls back to `DATABASE_URL` using isolated per-test schemas).
- `DATABASE_SSL_MODE` *(optional)*: Explicit SSL mode (`require`, `verify-full`, etc.). Automatically defaults to `require` for Supabase hosts and non-local production hosts.
- `DATABASE_USE_POOL` *(optional, default `true`)*: Set to `false` for serverless environments that manage connections externally.
- `DATABASE_POOL_MIN_SIZE` / `DATABASE_POOL_MAX_SIZE` / `DATABASE_POOL_TIMEOUT`: Connection pool tuning.

### Local PostgreSQL Setup & Migrations

1. Create the local database (and optional test database):
   ```powershell
   psql -U postgres -c "CREATE DATABASE aerovana;"
   psql -U postgres -c "CREATE DATABASE aerovana_test;"
   ```
2. Apply schema migrations (creates `tasks`, `evaluations`, indexes, and `schema_migrations`):
   ```powershell
   cd backend
   .\.venv\Scripts\python.exe -m app.core.migrations
   ```
   To inspect migration status without applying changes:
   ```powershell
   .\.venv\Scripts\python.exe -m app.core.migrations --status
   ```

---

## Image Storage (Supabase Storage)

Generated scene PNGs are persisted in the public Supabase Storage bucket `aerovana-scenes` (10 MB PNG-only) rather than relying on ephemeral local disk.

### Environment Variables

Set these in `backend/.env` (or your backend hosting provider such as Vercel/Render/Railway):

- `SUPABASE_URL`: Your Supabase project URL (e.g. `https://<project-ref>.supabase.co`)
- `SUPABASE_STORAGE_BUCKET`: Target public bucket name (default: `aerovana-scenes`)
- `SUPABASE_SERVICE_ROLE_KEY`: Backend service-role key used for authenticated uploads

> [!WARNING]
> **Security:** `SUPABASE_SERVICE_ROLE_KEY` grants privileged access to your Supabase project. Keep it strictly on the backend and **never** expose it to the Next.js frontend (`NEXT_PUBLIC_*`) or commit it to source control.

### New-Task & Evaluation Behavior

1. When a task is generated, the PNG is rendered to `AEROVANA_GENERATED_DIR` (`data/generated/`), uploaded to `/storage/v1/object/aerovana-scenes/{task_id}.png` with `Content-Type: image/png` and `x-upsert: true`, and only then is the task saved to PostgreSQL.
2. PostgreSQL stores the public URL (`{SUPABASE_URL}/storage/v1/object/public/aerovana-scenes/{task_id}.png`) in `tasks.image_url` and the durable object path (`{task_id}.png`) in `tasks.image_path`.
3. During validation or evaluation, `TaskRepository.get_image_path()` resolves legacy local paths, reuses cached PNGs in `AEROVANA_GENERATED_DIR`, or downloads the PNG from `tasks.image_url` into the local cache if missing.

### Migrating Legacy Local Images

To upload existing local PNGs referenced by PostgreSQL rows into Supabase Storage:

```powershell
cd backend
.\.venv\Scripts\python.exe scripts\migrate_local_images_to_supabase.py --dry-run
.\.venv\Scripts\python.exe scripts\migrate_local_images_to_supabase.py
```

---

## Running the FastAPI Backend

```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

- API base URL: `http://localhost:8000/api/v1`
- Interactive OpenAPI docs: `http://localhost:8000/docs`
- Generated images: uploaded to Supabase Storage (`aerovana-scenes` bucket) and served via public Supabase URLs; `AEROVANA_GENERATED_DIR` (`data/generated/`) is used only as a local cache/temp directory
- CORS enabled by default for `http://localhost:3000` (Next.js frontend).

---

## Running Tests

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
| `GET` | `/api/v1/analytics/summary` | Real aggregated metrics from PostgreSQL (tasks, validation, accuracy by model/capability/error) |

---

## Implementation Status & Providers

- **Implemented locally (no external API required):**
  - Deterministic `ScenePlanner` and `ProceduralFloodRenderer` (Pillow)
  - `GroundTruthEngine`, `QuestionGenerator`, `ReferenceAnswerEngine`, `TaskValidator`
  - PostgreSQL persistence (`DATABASE_URL`, migrations in `migrations/`) and Supabase Storage (`aerovana-scenes` bucket, local cache in `data/generated/`)
  - Deterministic scoring engine and real-data analytics aggregation
- **Mocked for repeatable testing:**
  - `mock-vision-v1` and `mock-vision-noisy` (`MockVisionProvider`) — deterministic local test adapters that inspect image bytes/questions without reading ground-truth metadata. They do not represent real VLM capabilities.
- **Requires external credentials:**
  - `gemini-2.5-flash` (`GeminiVisionProvider`) — requires `GEMINI_API_KEY` in `.env` or environment variables. When unconfigured, the backend reports `unconfigured` / `provider_unavailable` instead of fabricating responses.
