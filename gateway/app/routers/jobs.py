"""
Gateway job router.

POST /jobs  — accepts an image upload, creates a pending job, and immediately
              dispatches background processing. Returns the job_id so the
              client can begin polling. The HTTP response path is never blocked
              by AI inference.

GET /jobs/{job_id} — returns the current job state, including results once
                     the job reaches `completed`.

GET /jobs           — list recent jobs (paginated).
"""

import logging
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..config import settings
from ..database import get_db
from ..models import AnalysisResult as AnalysisResultModel
from ..models import Job
from ..services import ai_client
from shared.schemas import AnalysisResult, JobResponse, JobStatus, LabelScore

log = logging.getLogger(__name__)
router = APIRouter(prefix="/jobs", tags=["jobs"])

ALLOWED_CONTENT_TYPES = {
    "image/jpeg",
    "image/png",
    "image/webp",
    "image/gif",
    "image/bmp",
    "image/tiff",
}


# Background task: call AI Worker, persist result


async def _process_job(job_id: uuid.UUID, image_bytes: bytes, file_name: str) -> None:
    """Runs in FastAPI BackgroundTasks — never touches the response path."""
    from ..database import AsyncSessionLocal

    async with AsyncSessionLocal() as db:
        try:
            # Mark as processing
            job = await db.get(Job, job_id)
            if job is None:
                log.error("BG task: job %s not found", job_id)
                return

            job.status = JobStatus.processing
            job.updated_at = datetime.now(timezone.utc)
            await db.commit()

            # Call AI Worker
            response_data = await ai_client.analyze_image(
                job_id=str(job_id),
                image_bytes=image_bytes,
                file_name=file_name,
            )

            result_data = response_data["result"]

            # Persist result
            db_result = AnalysisResultModel(
                job_id=job_id,
                embedding=result_data["embedding"],
                labels=result_data["labels"],
                metadata_=result_data.get("metadata", {}),
            )
            db.add(db_result)

            job.status = JobStatus.completed
            job.updated_at = datetime.now(timezone.utc)
            await db.commit()
            log.info("Job %s completed successfully", job_id)

        except Exception as exc:
            log.exception("Job %s failed: %s", job_id, exc)
            async with AsyncSessionLocal() as err_db:
                job = await err_db.get(Job, job_id)
                if job:
                    job.status = JobStatus.failed
                    job.error = str(exc)
                    job.updated_at = datetime.now(timezone.utc)
                    await err_db.commit()


# Helpers


def _orm_to_schema(job: Job) -> JobResponse:
    result = None
    if job.result:
        result = AnalysisResult(
            embedding=list(job.result.embedding),
            labels=[LabelScore(**lbl) for lbl in job.result.labels],
            metadata=job.result.metadata_,
        )
    return JobResponse(
        job_id=job.id,
        status=JobStatus(job.status),
        file_name=job.file_name,
        created_at=job.created_at,
        updated_at=job.updated_at,
        result=result,
        error=job.error,
    )


# Endpoints


@router.post("", status_code=status.HTTP_202_ACCEPTED, response_model=JobResponse)
async def create_job(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
) -> JobResponse:
    """
    Upload an image and start processing.
    Returns immediately with status=pending and the job_id for polling.
    """
    if file.content_type not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Unsupported content type: {file.content_type}. Allowed: {ALLOWED_CONTENT_TYPES}",
        )

    image_bytes = await file.read()
    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    if len(image_bytes) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File too large. Maximum size: {settings.max_upload_size_mb} MB",
        )

    job = Job(file_name=file.filename or "upload")
    db.add(job)
    await db.flush()  # get job.id without committing
    await db.refresh(job)

    # Dispatch background processing — HTTP response is NOT blocked
    background_tasks.add_task(_process_job, job.id, image_bytes, job.file_name)

    log.info("Created job %s for file %s (%d bytes)", job.id, job.file_name, len(image_bytes))
    return _orm_to_schema(job)


@router.get("/{job_id}", response_model=JobResponse)
async def get_job(job_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> JobResponse:
    """Poll the current state of a job."""
    result = await db.execute(
        select(Job).where(Job.id == job_id).options(selectinload(Job.result))
    )
    job = result.scalar_one_or_none()
    if job is None:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")
    return _orm_to_schema(job)


@router.get("", response_model=list[JobResponse])
async def list_jobs(
    limit: int = 20,
    offset: int = 0,
    db: AsyncSession = Depends(get_db),
) -> list[JobResponse]:
    """Return the most recent jobs (newest first)."""
    result = await db.execute(
        select(Job)
        .options(selectinload(Job.result))
        .order_by(Job.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    jobs = result.scalars().all()
    return [_orm_to_schema(j) for j in jobs]
