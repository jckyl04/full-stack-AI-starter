# Heartstamp — Intelligent Visual Pipeline
A full-stack AI image analysis pipeline built with **Next.js**, **FastAPI**, and **CLIP ONNX Runtime**.
Upload any image — a technical diagram, invoice, or photograph — and the pipeline generates a 512-dimensional semantic embedding plus zero-shot classification labels, all persisted in PostgreSQL.
```
Browser → Gateway (FastAPI :8000) → AI Worker (FastAPI :8001, CLIP ONNX) → PostgreSQL + pgvector
```

---

## Quick Start

```bash
docker-compose up --build
```

Then open **http://localhost:3000**.

> **First run:** The AI Worker exports CLIP ViT-B/32 to ONNX on startup (~60 s). Subsequent starts reuse the cached ONNX models from the `model_cache` volume and are fast. The Gateway waits for the AI Worker's health check to pass before accepting traffic.

---

## Running Integration Tests

The tests hit the live stack — start it first, then:

```bash
cd tests
pip install -r requirements.txt
pytest -v
```

All 7 tests cover: gateway health, AI worker readiness, upload/job creation, polling to completion, embedding shape validation, database persistence, and invalid file rejection.

---

## Architecture Overview

### Services

| Service | Port | Role |
|---------|------|------|
| `postgres` | 5432 | PostgreSQL 16 + pgvector — job state + embeddings |
| `ai_worker` | 8001 | CLIP ONNX inference; returns 503 until model is loaded |
| `gateway` | 8000 | Upload handler, job state machine, AI Worker client |
| `frontend` | 3000 | Next.js — drag-drop upload, polling UI, results display |


### Binary Data Strategy

- **Client → Gateway**: `multipart/form-data` (standard browser file upload)
- **Gateway → AI Worker**: JSON body with base64-encoded image bytes

Using base64 JSON for the internal service call keeps the AI Worker a clean JSON API with no multipart streaming complexity.

---

## AI Model Choice: CLIP ViT-B/32 via ONNX Runtime

I chose `openai/clip-vit-base-patch32` model.

---

## Type Safety: Keeping Python and TypeScript in Sync

`shared/schemas.py` is the **single source of truth** for all API contracts. It contains Pydantic v2 models used by both the Gateway and AI Worker.

`scripts/generate_types.py` introspects those models via `model_json_schema()` and emits `frontend/src/types/api.ts`. This script runs automatically inside the frontend Docker build stage, so the TypeScript interfaces are always regenerated from the current Python schemas at image-build time.

**Schema evolution workflow:**

1. Edit `shared/schemas.py` (add/change/remove a field)
2. Run `python scripts/generate_types.py` locally to update `frontend/src/types/api.ts`
3. Fix any TypeScript compilation errors (`npm run type-check` inside `frontend/`)
4. The next `docker-compose up --build` will regenerate types and fail the build if any type errors remain

This means a breaking schema change is caught at build time, not at runtime.

---

## Environment Variables

### Gateway
| Variable | Default | Description |
|----------|---------|-------------|
| `DATABASE_URL` | `postgresql+asyncpg://heartstamp:heartstamp@postgres:5432/heartstamp` | Async PostgreSQL URL |
| `AI_WORKER_URL` | `http://ai_worker:8001` | AI Worker base URL |
| `AI_WORKER_TIMEOUT` | `120` | Seconds to wait for AI Worker response |
| `CORS_ORIGINS` | `["http://localhost:3000"]` | Allowed CORS origins |

### AI Worker
| Variable | Default | Description |
|----------|---------|-------------|
| `CLIP_MODEL_ID` | `openai/clip-vit-base-patch32` | Hugging Face model identifier |
| `MODEL_CACHE_DIR` | `/app/model_cache` | ONNX cache directory (mounted volume) |
