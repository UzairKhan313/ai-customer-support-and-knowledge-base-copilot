from typing import Any

from pydantic import BaseModel, Field


class PingRequest(BaseModel):
    message: str = Field(default="hello", max_length=200)


class JobQueued(BaseModel):
    job_id: str


class JobStatusRead(BaseModel):
    job_id: str
    status: str  # deferred | queued | in_progress | complete | not_found
    success: bool | None = None
    result: Any = None
