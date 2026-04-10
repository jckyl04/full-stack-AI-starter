"""
AI Worker service entry point.

Design decisions:
  1. Model loading happens inside the lifespan context manager before the
     server starts accepting requests. The /health endpoint returns 503 until
     the model is fully in memory, so docker-compose's healthcheck prevents
     the Gateway from routing requests too early.

  2. The ONNX model is exported to a Docker volume on first startup and reused
     on subsequent starts

  3. Inference runs in asyncio.to_thread() so the event loop is never blocked
     by CPU-bound numpy/ONNX operations, keeping the service responsive to
     concurrent requests.
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from .config import settings
from .routers.analyze import router as analyze_router
from .services import clip_service

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s — %(message)s",
)
log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.model_ready = False
    log.info("AI Worker starting — loading CLIP model (%s)…", settings.clip_model_id)

    try:
        await clip_service.load(
            model_id=settings.clip_model_id,
            cache_dir=settings.model_cache_dir,
            labels=settings.zero_shot_labels,
        )
        app.state.model_ready = True
        log.info("AI Worker ready — CLIP model loaded.")
    except Exception:
        log.exception("Fatal: CLIP model failed to load. Service will remain unavailable.")
    yield

    log.info("AI Worker shutting down.")


app = FastAPI(
    title="Heartstamp AI Worker",
    version="1.0.0",
    description="CLIP-based visual analysis service",
    lifespan=lifespan,
)

app.include_router(analyze_router)


@app.get("/health")
async def health():
    from fastapi import HTTPException
    from shared.schemas import HealthResponse

    ready = getattr(app.state, "model_ready", False)
    if not ready:
        raise HTTPException(
            status_code=503,
            detail={"status": "loading", "service": "ai_worker", "model_loaded": False},
        )
    return HealthResponse(status="ok", service="ai_worker", model_loaded=True)
