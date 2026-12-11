from fastapi import APIRouter, HTTPException, status

from app.api.deps import CurrentUser
from app.core.queue import QueueUnavailableError, enqueue, get_job_state
from app.schemas.job import JobQueued, JobStatusRead, PingRequest

# Development-only: lets you watch the queue work. Mounted only when APP_ENV=development.
router = APIRouter(tags=["jobs (dev)"])


def _unavailable(error: QueueUnavailableError) -> HTTPException:
    return HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(error))


@router.post("/ping", response_model=JobQueued, status_code=status.HTTP_202_ACCEPTED)
async def enqueue_ping(data: PingRequest, current_user: CurrentUser) -> JobQueued:
    try:
        job_id = await enqueue("ping_task", data.message)
    except QueueUnavailableError as error:
        raise _unavailable(error) from None
    return JobQueued(job_id=job_id)


@router.get("/{job_id}", response_model=JobStatusRead)
async def get_job(job_id: str, current_user: CurrentUser) -> JobStatusRead:
    try:
        job_status, success, result = await get_job_state(job_id)
    except QueueUnavailableError as error:
        raise _unavailable(error) from None
    return JobStatusRead(job_id=job_id, status=job_status.value, success=success, result=result)
