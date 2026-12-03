# AeroVana — Synthetic Visual Task & Evaluation Engine (MVP)

AeroVana is an on-demand synthetic visual task generation and multimodal benchmarking platform focused on **aerial and drone-view flood-rescue scenes**.

Each request generates **one** complete visual task:
1. **Scene Configuration** (`SceneConfig` via Pydantic v2)
2. **Deterministic Scene Planning & Procedural Rendering** (Pillow-based aerial flood renderer, no text labels inside images)
3. **Independent Ground-Truth Scene Graph** (pixel + normalized `[0, 1]` bounding boxes, visibility, occlusion, spatial relationships)
4. **Evidence-Backed Visual Question Generation** (object counting, spatial reasoning, occlusion/visibility, obstacle identification, cross-object reasoning)
5. **Deterministic Reference-Answer Generation** (computed directly from ground-truth entities, never via an LLM)
6. **Automated 10-Point Task Validation** (+ human visual review status support)
7. **Multimodal Model Evaluation & Analytics** (SQLite persistence, deterministic scoring, mock adapters + optional Gemini vision adapter)

---

## Setup & Installation (Windows / PowerShell)

```powershell
cd aerovana
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

> If `python` points to the Windows Store alias, use your installed Python 3.11+ executable directly (e.g. `C:\Users\<USER>\AppData\Local\Programs\Python\Python313\python.exe -m venv .venv`).

---

## Running the FastAPI Backend

```powershell
cd aerovana
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

- API base URL: `http://localhost:8000/api/v1`
- Interactive OpenAPI docs: `http://localhost:8000/docs`
- Generated images served at: `http://localhost:8000/generated/<task_id>.png`
- CORS enabled by default for `http://localhost:3000` (Next.js frontend).

---

## Running Tests

```powershell
cd aerovana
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
| `GET` | `/api/v1/analytics/summary` | Real aggregated metrics from SQLite (tasks, validation, accuracy by model/capability/error) |

---

## Implementation Status & Providers

- **Implemented locally (no external API required):**
  - Deterministic `ScenePlanner` and `ProceduralFloodRenderer` (Pillow)
  - `GroundTruthEngine`, `QuestionGenerator`, `ReferenceAnswerEngine`, `TaskValidator`
  - SQLite persistence (`data/database/aerovana.db`) and local PNG storage (`data/generated/`)
  - Deterministic scoring engine and real-data analytics aggregation
- **Mocked for repeatable testing:**
  - `mock-vision-v1` and `mock-vision-noisy` (`MockVisionProvider`) — deterministic local test adapters that inspect image bytes/questions without reading ground-truth metadata. They do not represent real VLM capabilities.
- **Requires external credentials:**
  - `gemini-2.5-flash` (`GeminiVisionProvider`) — requires `GEMINI_API_KEY` in `.env` or environment variables. When unconfigured, the backend reports `unconfigured` / `provider_unavailable` instead of fabricating responses.
