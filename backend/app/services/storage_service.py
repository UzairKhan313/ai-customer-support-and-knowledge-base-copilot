import logging
import re
import uuid

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError
from fastapi.concurrency import run_in_threadpool

from app.core.config import settings

logger = logging.getLogger(__name__)

# Anything that isn't a letter, digit, dot, underscore or dash
_UNSAFE_CHARS = re.compile(r"[^A-Za-z0-9._-]+")


def safe_filename(filename: str) -> str:
    """'../../etc/passwd' -> 'passwd', 'Return Policy (v2).pdf' -> 'Return_Policy_v2_.pdf'"""
    name = filename.replace("\\", "/").rsplit("/", 1)[-1]  # drop any folder part (path traversal)
    name = _UNSAFE_CHARS.sub("_", name).strip("._")
    return name[:200] or "file"


def document_key(organization_id: uuid.UUID, document_id: uuid.UUID, filename: str) -> str:
    """Where a document's file lives: {org}/{document}/{filename} (tenant first)."""
    return f"{organization_id}/{document_id}/{safe_filename(filename)}"


def replacement_key(organization_id: uuid.UUID, document_id: uuid.UUID, filename: str) -> str:
    """
    A replacement file's own place (M62). It usually has the SAME name as the file it
    replaces, which must survive until the new version is ready.
    """
    return f"{organization_id}/{document_id}/{uuid.uuid4().hex}/{safe_filename(filename)}"


class StorageService:
    """Thin async wrapper around an S3-compatible bucket."""

    def __init__(self, bucket: str | None = None) -> None:
        self.bucket = bucket or settings.s3_bucket
        # Creating a client doesn't connect yet. A client is thread-safe once created.
        self._client = boto3.session.Session().client(
            "s3",
            endpoint_url=settings.s3_endpoint,
            aws_access_key_id=settings.s3_access_key,
            aws_secret_access_key=settings.s3_secret_key,
            region_name=settings.s3_region,
            config=Config(
                signature_version="s3v4",
                s3={"addressing_style": "path"},  # http://host/bucket/key (needed for RustFS/MinIO)
                connect_timeout=3,
                read_timeout=30,
                retries={"max_attempts": 2, "mode": "standard"},
            ),
        )

    # boto3 is synchronous → every call runs in a worker thread so the event loop never blocks

    async def ensure_bucket(self) -> None:
        """Create the bucket if it doesn't exist yet (safe to call on every startup)."""
        await run_in_threadpool(self._ensure_bucket_sync)

    def _ensure_bucket_sync(self) -> None:
        try:
            self._client.head_bucket(Bucket=self.bucket)
        except ClientError as error:
            if error.response["Error"]["Code"] in ("404", "NoSuchBucket", "NotFound"):
                self._client.create_bucket(Bucket=self.bucket)
                logger.info("Created storage bucket %r", self.bucket)
            else:
                raise

    async def upload(self, key: str, data: bytes, content_type: str) -> None:
        await run_in_threadpool(
            self._client.put_object,
            Bucket=self.bucket,
            Key=key,
            Body=data,
            ContentType=content_type,
        )

    async def download(self, key: str) -> bytes:
        def _read() -> bytes:
            response = self._client.get_object(Bucket=self.bucket, Key=key)
            return response["Body"].read()

        try:
            return await run_in_threadpool(_read)
        except ClientError as error:
            if error.response["Error"]["Code"] in ("NoSuchKey", "404"):
                raise FileNotFoundError(key) from error
            raise

    async def delete(self, key: str) -> None:
        """Delete a file (no error if it doesn't exist)."""
        await run_in_threadpool(self._client.delete_object, Bucket=self.bucket, Key=key)


# One shared instance for the app (like the DB engine)
storage = StorageService()
