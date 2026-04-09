"""
Gateway service entry point.

Responsibilities:
  - Accept image uploads from the frontend
  - Persist job state to PostgreSQL
  - Dispatch work to the AI Worker (non-blocking, via BackgroundTasks)
  - Expose polling endpoint for job status
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .database import create_tables
from .routers import jobs
from .services.ai_client import close_client

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s — %(message)s",
)
log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    log.info("Gateway starting up — creating database tables…")
    await create_tables()
    log.info("Gateway ready.")
    yield
    log.info("Gateway shutting down — closing AI Worker HTTP client…")
    await close_client()


app = FastAPI(
    title="Heartstamp Gateway",
    version="1.0.0",
    description="Image processing pipeline gateway",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(jobs.router)


@app.get("/health")
async def health():
    return {"status": "ok", "service": "gateway"}
