"""
Shared Pydantic v2 schemas — single source of truth for Gateway, AI Worker,
and generated TypeScript types in the frontend.

Run `python scripts/generate_types.py` to regenerate frontend/src/types/api.ts.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


# Enumerations


class JobStatus(str, Enum):
    pending = "pending"
    processing = "processing"
    completed = "completed"
    failed = "failed"


# Label / embedding primitives

class LabelScore(BaseModel):
    """A zero-shot classification result from CLIP."""

    label: str = Field(..., description="Human-readable class label")
    score: float = Field(..., ge=0.0, le=1.0, description="Cosine similarity score (0–1)")


class AnalysisResult(BaseModel):
    """Output produced by the AI Worker and persisted in the database."""

    embedding: list[float] = Field(
        ...,
        description="512-dimensional CLIP image embedding (float32 values)",
    )
    labels: list[LabelScore] = Field(
        ...,
        description="Zero-shot classification labels ranked by similarity score",
    )
    metadata: dict[str, Any] = Field(
        default_factory=dict,
        description="Ancillary data: image dimensions, model version, inference_ms, etc.",
    )


# Gateway ↔ AI Worker contract


class AnalyzeRequest(BaseModel):
    """Payload sent from Gateway to AI Worker."""

    job_id: uuid.UUID = Field(..., description="Parent job identifier")
    image_b64: str = Field(..., description="Base-64 encoded raw image bytes")
    file_name: str = Field(..., description="Original file name (for metadata)")


class AnalyzeResponse(BaseModel):
    """Response returned from AI Worker to Gateway."""

    job_id: uuid.UUID
    result: AnalysisResult

# Public API (Client ↔ Gateway)


class JobResponse(BaseModel):
    """Returned on every GET /jobs/{job_id} poll and on initial POST /jobs."""

    job_id: uuid.UUID
    status: JobStatus
    file_name: str
    created_at: datetime
    updated_at: datetime
    result: AnalysisResult | None = Field(
        default=None,
        description="Populated once status == completed",
    )
    error: str | None = Field(
        default=None,
        description="Populated once status == failed",
    )


class JobListResponse(BaseModel):
    """Paginated list of jobs."""

    jobs: list[JobResponse]
    total: int

# Health

class HealthResponse(BaseModel):
    status: str
    service: str
    model_loaded: bool = False
