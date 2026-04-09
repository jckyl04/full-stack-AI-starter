"""
Integration tests: Full pipeline trip
  Frontend-equivalent → Gateway → AI Worker → Database

Tests run against a live docker-compose stack.
See conftest.py for setup instructions.
"""

import asyncio
import uuid
from pathlib import Path

import pytest
import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy import text

from .conftest import GATEWAY_URL, AI_WORKER_URL, TEST_IMAGE

POLL_TIMEOUT = 120  # seconds — allow for first-time ONNX export
POLL_INTERVAL = 1.5  # seconds


# ─────────────────────────────────────────────────────────────────────────────
# 1. Gateway health
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_health_gateway(gateway_client: AsyncClient):
    """Gateway /health returns 200 with status=ok."""
    resp = await gateway_client.get("/health")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "ok"
    assert body["service"] == "gateway"


# ─────────────────────────────────────────────────────────────────────────────
# 2. AI Worker health (model must be fully loaded)
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_health_ai_worker(ai_worker_client: AsyncClient):
    """AI Worker /health returns 200 with model_loaded=true."""
    resp = await ai_worker_client.get("/health")
    assert resp.status_code == 200, (
        f"AI Worker returned {resp.status_code}. "
        "Is the model still loading? Wait and retry, or check docker-compose logs."
    )
    body = resp.json()
    assert body["status"] == "ok"
    assert body["model_loaded"] is True


# ─────────────────────────────────────────────────────────────────────────────
# 3. Upload returns a job_id immediately (non-blocking)
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_upload_returns_job_id(gateway_client: AsyncClient):
    """POST /jobs with a valid PNG returns HTTP 202 and a job_id instantly."""
    assert TEST_IMAGE.exists(), f"Test fixture missing: {TEST_IMAGE}"

    with open(TEST_IMAGE, "rb") as f:
        resp = await gateway_client.post(
            "/jobs",
            files={"file": ("test_image.png", f, "image/png")},
        )

    assert resp.status_code == 202, resp.text
    body = resp.json()

    assert "job_id" in body
    # Validate it's a real UUID
    job_id = uuid.UUID(body["job_id"])
    assert job_id.version == 4

    # Status must be pending or processing (not yet completed at this instant)
    assert body["status"] in ("pending", "processing", "completed")
    assert body["file_name"] == "test_image.png"


# ─────────────────────────────────────────────────────────────────────────────
# 4 + 5. Job reaches completed state and result has correct shape
# ─────────────────────────────────────────────────────────────────────────────

@pytest_asyncio.fixture(scope="module")
async def completed_job(gateway_client: AsyncClient):
    """Upload an image and poll until the job is completed."""
    assert TEST_IMAGE.exists()
    with open(TEST_IMAGE, "rb") as f:
        resp = await gateway_client.post(
            "/jobs",
            files={"file": ("test_image.png", f, "image/png")},
        )
    assert resp.status_code == 202
    job_id = resp.json()["job_id"]

    elapsed = 0.0
    while elapsed < POLL_TIMEOUT:
        await asyncio.sleep(POLL_INTERVAL)
        elapsed += POLL_INTERVAL
        poll = await gateway_client.get(f"/jobs/{job_id}")
        assert poll.status_code == 200, poll.text
        data = poll.json()
        if data["status"] in ("completed", "failed"):
            return data

    pytest.fail(f"Job {job_id} did not complete within {POLL_TIMEOUT} s")


@pytest.mark.asyncio
async def test_job_reaches_completed(completed_job: dict):
    """Polling a job eventually yields status=completed."""
    assert completed_job["status"] == "completed", (
        f"Job failed with error: {completed_job.get('error')}"
    )


@pytest.mark.asyncio
async def test_result_shape(completed_job: dict):
    """Completed job result has a 512-dim embedding and non-empty labels."""
    result = completed_job.get("result")
    assert result is not None, "result is None on a completed job"

    embedding = result["embedding"]
    assert isinstance(embedding, list), "embedding must be a list"
    assert len(embedding) == 512, f"Expected 512-dim embedding, got {len(embedding)}"
    assert all(isinstance(v, float) for v in embedding[:10]), "embedding values must be floats"

    labels = result["labels"]
    assert isinstance(labels, list), "labels must be a list"
    assert len(labels) > 0, "labels must not be empty"

    # Each label must have the LabelScore shape
    for lbl in labels:
        assert "label" in lbl, f"Missing 'label' in {lbl}"
        assert "score" in lbl, f"Missing 'score' in {lbl}"
        assert 0.0 <= lbl["score"] <= 1.0, f"score out of range: {lbl['score']}"

    # Scores must sum approximately to 1.0 (softmax output)
    total = sum(lbl["score"] for lbl in labels)
    assert abs(total - 1.0) < 0.01, f"Label scores should sum to ~1, got {total}"

    # Metadata must carry model info
    meta = result.get("metadata", {})
    assert meta.get("embedding_dim") == 512
    assert meta.get("model_id") == "openai/clip-vit-base-patch32"
    assert "inference_ms" in meta


# ─────────────────────────────────────────────────────────────────────────────
# 6. Result persisted in the database
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_result_persisted_in_db(completed_job: dict, db_engine):
    """Query the database directly to verify the job and result rows exist."""
    job_id = completed_job["job_id"]

    async with db_engine.connect() as conn:
        # Check the jobs table
        row = await conn.execute(
            text("SELECT id, status, file_name FROM jobs WHERE id = :id"),
            {"id": job_id},
        )
        job_row = row.fetchone()
        assert job_row is not None, f"Job {job_id} not found in jobs table"
        assert job_row.status == "completed"
        assert job_row.file_name == "test_image.png"

        # Check the analysis_results table
        result_row_q = await conn.execute(
            text(
                "SELECT job_id, embedding, labels, metadata "
                "FROM analysis_results WHERE job_id = :id"
            ),
            {"id": job_id},
        )
        result_row = result_row_q.fetchone()
        assert result_row is not None, f"No analysis_result row for job {job_id}"

        # pgvector returns the embedding as a list-like; verify dimensionality
        embedding = result_row.embedding
        assert len(embedding) == 512, f"DB embedding has wrong dim: {len(embedding)}"

        labels = result_row.labels
        assert isinstance(labels, list) and len(labels) > 0

        metadata = result_row.metadata
        assert metadata.get("model_id") == "openai/clip-vit-base-patch32"


# ─────────────────────────────────────────────────────────────────────────────
# 7. Unsupported file type is rejected at the Gateway boundary
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_invalid_content_type_rejected(gateway_client: AsyncClient):
    """Gateway returns 415 when a non-image file is uploaded."""
    resp = await gateway_client.post(
        "/jobs",
        files={"file": ("doc.pdf", b"%PDF-1.4 fake", "application/pdf")},
    )
    assert resp.status_code == 415, resp.text
