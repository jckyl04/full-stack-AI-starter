"""AI Worker analyze router — POST /analyze"""

import logging

from fastapi import APIRouter, HTTPException, Request, status

from shared.schemas import AnalyzeRequest, AnalyzeResponse, AnalysisResult, LabelScore
from ..services import clip_service

log = logging.getLogger(__name__)
router = APIRouter(tags=["analyze"])


@router.post("/analyze", response_model=AnalyzeResponse)
async def analyze(request: Request, body: AnalyzeRequest) -> AnalyzeResponse:
    """
    Analyze an image and return CLIP embeddings + zero-shot classification labels.

    The endpoint is fully non-blocking: CPU inference runs in a thread pool
    via asyncio.to_thread(), leaving the event loop free for concurrent requests.
    """
    if not request.app.state.model_ready:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Model is still loading. Retry in a few seconds.",
        )

    log.info("Analyzing image for job %s (%s)", body.job_id, body.file_name)

    try:
        embedding, labels, metadata = await clip_service.analyze(body.image_b64)
    except Exception as exc:
        log.exception("Inference failed for job %s: %s", body.job_id, exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Inference error: {exc}",
        ) from exc

    result = AnalysisResult(
        embedding=embedding,
        labels=[LabelScore(**lbl) for lbl in labels],
        metadata=metadata,
    )

    log.info(
        "Job %s analysis complete — top label: %s (%.3f), inference: %.0f ms",
        body.job_id,
        labels[0]["label"] if labels else "—",
        labels[0]["score"] if labels else 0.0,
        metadata.get("inference_ms", 0),
    )

    return AnalyzeResponse(job_id=body.job_id, result=result)
