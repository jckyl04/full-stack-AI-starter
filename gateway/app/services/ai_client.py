"""
Async HTTP client for communicating with the AI Worker service.

Binary strategy:
  Client → Gateway  : multipart/form-data  (handled by FastAPI UploadFile)
  Gateway → AI Worker : JSON with base64-encoded image bytes

This avoids re-implementing multipart streaming over the internal network and
keeps the service boundary clean — AI Worker is a pure JSON API.
"""

import base64
import logging

import httpx

from ..config import settings

log = logging.getLogger(__name__)

# A single shared client is reused across requests (connection pooling).
_client: httpx.AsyncClient | None = None


def get_client() -> httpx.AsyncClient:
    global _client
    if _client is None or _client.is_closed:
        _client = httpx.AsyncClient(
            base_url=settings.ai_worker_url,
            timeout=settings.ai_worker_timeout,
        )
    return _client


async def close_client() -> None:
    global _client
    if _client and not _client.is_closed:
        await _client.aclose()


async def analyze_image(
    job_id: str,
    image_bytes: bytes,
    file_name: str,
) -> dict:
    """
    POST /analyze to AI Worker.

    Returns the raw JSON dict from AnalyzeResponse.
    Raises httpx.HTTPStatusError on non-2xx responses.
    """
    client = get_client()
    payload = {
        "job_id": job_id,
        "image_b64": base64.b64encode(image_bytes).decode(),
        "file_name": file_name,
    }
    log.info("Sending image to AI Worker: job_id=%s file=%s bytes=%d", job_id, file_name, len(image_bytes))
    response = await client.post("/analyze", json=payload)
    response.raise_for_status()
    return response.json()
